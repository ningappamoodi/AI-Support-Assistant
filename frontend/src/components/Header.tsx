interface HeaderProps {
  apiHealthy: boolean | null;
}

export function Header({ apiHealthy }: HeaderProps) {
  const statusLabel =
    apiHealthy === null ? 'Checking API…' : apiHealthy ? 'API Connected' : 'API Offline';

  return (
    <header className="app-header">
      <div>
        <h1>AI Support Assistant</h1>
        <p className="subtitle">Knowledge-grounded support search and Q&amp;A</p>
      </div>
      <span className="status-badge" data-status={apiHealthy === null ? 'pending' : apiHealthy ? 'online' : 'offline'}>
        {statusLabel}
      </span>
    </header>
  );
}
