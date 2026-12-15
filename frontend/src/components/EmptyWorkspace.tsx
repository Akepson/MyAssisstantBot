const foundationPrinciples = [
  { number: "01", title: "Your models", description: "Connect to models running locally through Ollama." },
  { number: "02", title: "Your data", description: "Keep conversations ephemeral unless you enable local history." },
  { number: "03", title: "One assistant", description: "Share the same backend behavior across desktop, web, and CLI." },
];

export function EmptyWorkspace() {
  return (
    <section className="empty-workspace" aria-labelledby="welcome-title">
      <div className="welcome-mark" aria-hidden="true"><span /><span /><span /></div>
      <p className="eyebrow">A CLEAN START</p>
      <h2 id="welcome-title">Your workspace is taking shape.</h2>
      <p className="welcome-description">
        This is the new shared interface foundation. The next step is connecting
        it to Akepson&apos;s existing local API and streaming conversation flow.
      </p>
      <div className="principle-grid">
        {foundationPrinciples.map((principle) => (
          <article className="principle-card" key={principle.number}>
            <span className="principle-number">{principle.number}</span>
            <h3>{principle.title}</h3>
            <p>{principle.description}</p>
          </article>
        ))}
      </div>
      <p className="integration-note">
        The current FastAPI browser client remains available while this interface is developed.
      </p>
    </section>
  );
}
