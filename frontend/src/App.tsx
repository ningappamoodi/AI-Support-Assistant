import { useEffect, useState } from 'react';
import { Header } from './components';
import { checkHealth } from './services/api';

export default function App() {
  const [apiHealthy, setApiHealthy] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    checkHealth()
      .then((res) => {
        if (active) {
          setApiHealthy(res.status === 'ok');
        }
      })
      .catch(() => {
        if (active) {
          setApiHealthy(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="app-shell">
      <Header apiHealthy={apiHealthy} />
      <main className="app-main">
        <section className="card">
          <h2>Workspace Ready</h2>
          <p>
            Upload PDF or TXT support documents and ask grounded questions against your
            knowledge base.
          </p>
        </section>
      </main>
    </div>
  );
}
