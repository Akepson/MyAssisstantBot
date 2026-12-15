import type { AvailableModel } from "../api/client";

interface ModelCatalogueProps {
  models: AvailableModel[];
  isLoading: boolean;
  error: string | null;
  onRefresh: () => void;
}

function formatSize(bytes: number | null | undefined): string | null {
  if (bytes === null || bytes === undefined || bytes <= 0) return null;
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = bytes;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return `${size.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function ModelCatalogue({ models, isLoading, error, onRefresh }: ModelCatalogueProps) {
  return (
    <section className="model-catalogue" aria-labelledby="models-title">
      <div className="panel-header">
        <div>
          <p className="eyebrow">OLLAMA</p>
          <h2 id="models-title">Installed local models</h2>
        </div>
        <button className="secondary-button" type="button" onClick={onRefresh} disabled={isLoading}>
          {isLoading ? "Refreshing…" : "Refresh"}
        </button>
      </div>
      {error ? (
        <p className="model-error" role="alert">{error}</p>
      ) : models.length === 0 ? (
        <p className="model-empty">
          No installed models were returned. Pull a model with Ollama, then refresh this list.
        </p>
      ) : (
        <ul className="model-grid">
          {models.map((model) => {
            const size = formatSize(model.size_bytes);
            const metadata = [model.parameter_size, model.quantization_level, size]
              .filter((value): value is string => Boolean(value));
            return (
              <li className="model-card" key={model.name}>
                <span className="model-marker" aria-hidden="true" />
                <div>
                  <strong>{model.name}</strong>
                  <p>{metadata.length > 0 ? metadata.join(" · ") : "Local Ollama model"}</p>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
