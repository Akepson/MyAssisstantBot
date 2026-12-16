//! Tauri desktop shell and local Python backend lifecycle.

use std::{
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::Mutex,
    thread,
    time::{Duration, Instant},
};

use tauri::{AppHandle, Manager, RunEvent, State};

const BACKEND_START_TIMEOUT: Duration = Duration::from_secs(20);
const BACKEND_STOP_TIMEOUT: Duration = Duration::from_secs(3);

#[derive(Clone, Debug, serde::Serialize)]
struct DesktopConnection {
    api_base_url: String,
    api_token: String,
}

struct ManagedBackend {
    child: Child,
    port: u16,
    token: String,
}

impl ManagedBackend {
    fn connection(&self) -> DesktopConnection {
        DesktopConnection {
            api_base_url: format!("http://127.0.0.1:{}", self.port),
            api_token: self.token.clone(),
        }
    }

    fn is_ready(&mut self) -> Result<bool, String> {
        match self.child.try_wait() {
            Ok(Some(_)) => Ok(false),
            Err(error) => Err(format!(
                "Could not inspect the local backend process: {error}"
            )),
            Ok(None) => Ok(probe_backend(self.port, &self.token)),
        }
    }

    fn shutdown(&mut self) {
        if self.child.try_wait().ok().flatten().is_some() {
            return;
        }

        signal_backend_shutdown(&mut self.child);
        let deadline = Instant::now() + BACKEND_STOP_TIMEOUT;
        while Instant::now() < deadline {
            if self.child.try_wait().ok().flatten().is_some() {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }

        // A stuck backend must not survive the desktop application.
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

impl Drop for ManagedBackend {
    fn drop(&mut self) {
        self.shutdown();
    }
}

#[derive(Default)]
struct BackendManager {
    managed: Mutex<Option<ManagedBackend>>,
}

impl BackendManager {
    fn start(&self, app: &AppHandle) -> Result<DesktopConnection, String> {
        let mut managed = self
            .managed
            .lock()
            .map_err(|_| "The backend process manager is unavailable.".to_string())?;

        if let Some(existing) = managed.as_mut() {
            if existing.is_ready()? {
                return Ok(existing.connection());
            }
        }
        managed.take();

        let port = reserve_loopback_port()?;
        let token = generate_api_token()?;
        let mut command = backend_command(app, port)?;
        command
            .env("MYASSISTANT_API_TOKEN", &token)
            .env("MYASSISTANT_ENVIRONMENT", "production")
            .env("MYASSISTANT_ALLOW_TAURI_ORIGIN", "true")
            .env("MYASSISTANT_LOG_LEVEL", "WARNING")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());

        configure_process_group(&mut command);
        let child = command
            .spawn()
            .map_err(|error| format!("Could not start the local Python backend: {error}"))?;
        let mut backend = ManagedBackend { child, port, token };

        if let Err(error) = wait_for_backend(&mut backend) {
            backend.shutdown();
            return Err(error);
        }

        let connection = backend.connection();
        *managed = Some(backend);
        Ok(connection)
    }

    fn shutdown(&self) {
        if let Ok(mut managed) = self.managed.lock() {
            if let Some(mut backend) = managed.take() {
                backend.shutdown();
            }
        }
    }
}

impl Drop for BackendManager {
    fn drop(&mut self) {
        self.shutdown();
    }
}

#[tauri::command]
fn start_backend(
    app: AppHandle,
    manager: State<'_, BackendManager>,
) -> Result<DesktopConnection, String> {
    manager.start(&app)
}

fn reserve_loopback_port() -> Result<u16, String> {
    let listener = TcpListener::bind(("127.0.0.1", 0))
        .map_err(|error| format!("Could not reserve a local API port: {error}"))?;
    listener
        .local_addr()
        .map(|address| address.port())
        .map_err(|error| format!("Could not read the reserved local API port: {error}"))
}

fn generate_api_token() -> Result<String, String> {
    let mut bytes = [0_u8; 32];
    getrandom::fill(&mut bytes)
        .map_err(|error| format!("Could not generate an in-memory API token: {error}"))?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}

fn wait_for_backend(backend: &mut ManagedBackend) -> Result<(), String> {
    let deadline = Instant::now() + BACKEND_START_TIMEOUT;
    loop {
        if let Some(status) = backend
            .child
            .try_wait()
            .map_err(|error| format!("Could not inspect the local backend process: {error}"))?
        {
            return Err(format!(
                "The local Python backend exited during startup ({status})."
            ));
        }
        if probe_backend(backend.port, &backend.token) {
            return Ok(());
        }
        if Instant::now() >= deadline {
            return Err("The local Python backend did not become ready within 20 seconds.".into());
        }
        thread::sleep(Duration::from_millis(200));
    }
}

fn probe_backend(port: u16, token: &str) -> bool {
    let address = format!("127.0.0.1:{port}");
    let Ok(mut stream) = TcpStream::connect_timeout(
        &address.parse().expect("a loopback socket address is valid"),
        Duration::from_millis(250),
    ) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
    let request = format!(
        "GET /api/v1/settings HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {token}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }

    let mut response = Vec::new();
    if stream.take(16 * 1024).read_to_end(&mut response).is_err() {
        return false;
    }
    let response = String::from_utf8_lossy(&response);
    response.starts_with("HTTP/1.1 200") && response.contains("\"persistence_mode\"")
}

#[cfg(debug_assertions)]
fn project_root() -> Result<PathBuf, String> {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .ancestors()
        .nth(2)
        .map(PathBuf::from)
        .ok_or_else(|| "Could not locate the Akepson repository root.".to_string())
}

#[cfg(debug_assertions)]
fn backend_command(_app: &AppHandle, port: u16) -> Result<Command, String> {
    let root = project_root()?;
    let python = if cfg!(windows) {
        root.join(".venv").join("Scripts").join("python.exe")
    } else {
        root.join(".venv").join("bin").join("python")
    };
    if !python.is_file() {
        return Err(
            "The project virtual environment is missing. Run uv sync --locked --group dev from the repository root, then restart the desktop app."
                .into(),
        );
    }

    let mut command = Command::new(python);
    let port_argument = port.to_string();
    command.current_dir(root).args([
        "-c",
        "from myassistant.cli.main import main; main()",
        "serve",
        "--port",
        &port_argument,
    ]);
    Ok(command)
}

#[cfg(not(debug_assertions))]
fn backend_command(app: &AppHandle, port: u16) -> Result<Command, String> {
    let executable = app
        .path()
        .resolve_external_bin("myassistant-backend")
        .map_err(|error| format!("Could not locate the bundled Akepson backend: {error}"))?;
    let data_directory = user_data_directory()?;

    let mut command = Command::new(executable);
    let port_argument = port.to_string();
    command
        .current_dir(data_directory)
        .args(["serve", "--port", &port_argument]);
    Ok(command)
}

#[cfg(not(debug_assertions))]
fn user_data_directory() -> Result<PathBuf, String> {
    let home = std::env::var_os("HOME")
        .map(PathBuf::from)
        .ok_or_else(|| "Could not locate the current user's home directory.".to_string())?;
    let data_directory = home.join(".myassistant");
    std::fs::create_dir_all(&data_directory)
        .map_err(|error| format!("Could not create the local Akepson data directory: {error}"))?;
    Ok(data_directory)
}

fn configure_process_group(command: &mut Command) {
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        command.process_group(0);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(windows_sys::Win32::System::Threading::CREATE_NEW_PROCESS_GROUP);
    }
}

fn signal_backend_shutdown(child: &mut Child) {
    #[cfg(unix)]
    {
        let process_group = -(child.id() as i32);
        // The child was started in its own process group above.
        let _ = unsafe { libc::kill(process_group, libc::SIGTERM) };
    }
    #[cfg(windows)]
    {
        // A new process group lets the Python server handle Ctrl+Break and close cleanly.
        let _ = unsafe {
            windows_sys::Win32::System::Console::GenerateConsoleCtrlEvent(
                windows_sys::Win32::System::Console::CTRL_BREAK_EVENT,
                child.id(),
            )
        };
    }
}

pub fn run() {
    let app = tauri::Builder::default()
        .manage(BackendManager::default())
        .invoke_handler(tauri::generate_handler![start_backend])
        .build(tauri::generate_context!())
        .expect("error while building the Akepson desktop application");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            handle.state::<BackendManager>().shutdown();
        }
    });
}

#[cfg(test)]
mod tests {
    use super::{generate_api_token, reserve_loopback_port};

    #[test]
    fn api_token_is_cryptographically_generated_and_header_safe() {
        let token = generate_api_token().expect("OS randomness should be available");
        assert_eq!(token.len(), 64);
        assert!(token.bytes().all(|byte| byte.is_ascii_hexdigit()));
    }

    #[test]
    fn backend_port_is_reserved_on_ipv4_loopback() {
        let port = reserve_loopback_port().expect("a free loopback port should be available");
        assert_ne!(port, 0);
    }
}
