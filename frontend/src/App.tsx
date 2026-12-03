import { useState } from 'react';
import type { UserRole } from './api/contracts';
import { NewSubmissionForm } from './components/NewSubmissionForm';
import { SubmissionDashboard } from './components/SubmissionDashboard';
import { SubmissionReview } from './components/SubmissionReview';
import styles from './App.module.css';

type Screen = { kind: 'dashboard' } | { kind: 'new' } | { kind: 'detail'; id: string };

export function App() {
  const [role, setRole] = useState<UserRole>('marketing');
  const [screen, setScreen] = useState<Screen>({ kind: 'dashboard' });
  const dashboard = () => setScreen({ kind: 'dashboard' });
  const open = (id: string) => setScreen({ kind: 'detail', id });
  return (
    <div className={styles.app}>
      <header className={styles.header}>
        <div>
          <strong>FCB</strong>
          <span className={styles.headerDivider}>|</span> Marketing compliance
        </div>
        <label className={styles.roleLabel} htmlFor="demo-role">
          Demo role
          <select
            id="demo-role"
            value={role}
            onChange={(event) => {
              setRole(event.target.value === 'compliance' ? 'compliance' : 'marketing');
              dashboard();
            }}
          >
            <option value="marketing">Marketing</option>
            <option value="compliance">Compliance</option>
          </select>
        </label>
      </header>
      <div className={styles.layout}>
        <nav className={styles.sidebar} aria-label="Main navigation">
          <p>WORKSPACE</p>
          <button className={screen.kind !== 'new' ? styles.navActive : ''} onClick={dashboard}>
            Submissions
          </button>
          {role === 'marketing' && (
            <button
              className={screen.kind === 'new' ? styles.navActive : ''}
              onClick={() => setScreen({ kind: 'new' })}
            >
              New submission
            </button>
          )}
          <p className={styles.demoNotice}>Demo identities are not authentication.</p>
        </nav>
        <main className={styles.main}>
          {screen.kind === 'dashboard' && (
            <SubmissionDashboard
              key={role}
              role={role}
              onOpen={open}
              onNew={() => setScreen({ kind: 'new' })}
            />
          )}
          {screen.kind === 'new' && (
            <NewSubmissionForm role={role} onOpen={open} onCancel={dashboard} />
          )}
          {screen.kind === 'detail' && (
            <SubmissionReview
              key={`${role}-${screen.id}`}
              id={screen.id}
              role={role}
              onBack={dashboard}
            />
          )}
        </main>
      </div>
    </div>
  );
}
