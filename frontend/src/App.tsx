import styles from './App.module.css';

export function App() {
  return (
    <main className={styles.page}>
      <header>
        <p className={styles.eyebrow}>First County Bank</p>
        <h1>Marketing compliance pre-review</h1>
      </header>
      <section aria-labelledby="foundation-title" className={styles.card}>
        <h2 id="foundation-title">Application foundation</h2>
        <p>The submission and review workflow is not available yet.</p>
        <p>Compliance retains responsibility for all final decisions.</p>
      </section>
    </main>
  );
}
