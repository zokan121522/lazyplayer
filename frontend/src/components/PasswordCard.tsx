import { useState, type FormEvent } from 'react';
import { api } from '../api/client';

export default function PasswordCard() {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [repeat, setRepeat] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setDone(false);
    if (next.length < 8) return setError('Mínimo 8 caracteres.');
    if (next !== repeat) return setError('Las contraseñas nuevas no coinciden.');
    setError(null);
    setBusy(true);
    try {
      await api.changePassword(current, next);
      setCurrent('');
      setNext('');
      setRepeat('');
      setDone(true);
    } catch (err) {
      const message = err instanceof Error ? err.message : '';
      // El mensaje llega como «400 motivo»: se enseña solo el motivo.
      setError(message.startsWith('400 ') ? message.slice(4) : 'No se pudo cambiar la contraseña.');
    } finally {
      setBusy(false);
    }
  };

  const field = (label: string, value: string, set: (v: string) => void, autoComplete: string) => (
    <label className="settings__field">
      <span>{label}</span>
      <input
        type="password"
        value={value}
        onChange={(e) => set(e.target.value)}
        autoComplete={autoComplete}
        required
      />
    </label>
  );

  return (
    <form className="settings__card" onSubmit={submit} noValidate>
      <h2 className="settings__section">Contraseña</h2>
      {field('Contraseña actual', current, setCurrent, 'current-password')}
      {field('Nueva (mínimo 8)', next, setNext, 'new-password')}
      {field('Repite la nueva', repeat, setRepeat, 'new-password')}
      {error && <p className="page__error">{error}</p>}
      <div className="settings__actions">
        <button className="btn btn--primary" type="submit" disabled={busy || !current}>
          {busy ? 'Cambiando…' : 'Cambiar contraseña'}
        </button>
        {done && <span className="settings__saved">✓ Contraseña cambiada</span>}
      </div>
    </form>
  );
}
