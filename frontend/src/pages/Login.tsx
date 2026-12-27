import { useState, type FormEvent } from 'react';
import { useAuth } from '../context/AuthContext';

export default function Login() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (mode === 'register' && password.length < 8) {
      setError('La contraseña debe tener al menos 8 caracteres.');
      return;
    }
    setBusy(true);
    try {
      if (mode === 'login') {
        await login(username, password);
      } else {
        await register(username, password);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Error desconocido';
      if (msg.includes('409')) {
        setError('Ese nombre de usuario ya existe.');
      } else if (msg.includes('401')) {
        setError('Usuario o contraseña incorrectos.');
      } else {
        setError('No se pudo conectar con el servidor.');
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <form className="login__card" onSubmit={submit}>
        <img className="login__logo" src="/logo-completo.png" alt="LazyPlayer" />
        <h1 className="login__title">
          {mode === 'login' ? 'Inicia sesión' : 'Crea tu cuenta'}
        </h1>
        <input
          className="login__input"
          type="text"
          placeholder="Usuario"
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
          minLength={3}
        />
        <input
          className="login__input"
          type="password"
          placeholder="Contraseña"
          autoComplete={
            mode === 'login' ? 'current-password' : 'new-password'
          }
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={mode === 'register' ? 8 : 1}
        />
        {error && <p className="login__error">{error}</p>}
        <button className="login__submit" type="submit" disabled={busy}>
          {busy
            ? 'Un momento...'
            : mode === 'login'
              ? 'Entrar'
              : 'Registrarse'}
        </button>
        <p className="login__switch">
          {mode === 'login' ? (
            <>
              ¿Aún no tienes cuenta?{' '}
              <button
                type="button"
                className="login__link"
                onClick={() => {
                  setMode('register');
                  setError(null);
                }}
              >
                Regístrate
              </button>
            </>
          ) : (
            <>
              ¿Ya tienes cuenta?{' '}
              <button
                type="button"
                className="login__link"
                onClick={() => {
                  setMode('login');
                  setError(null);
                }}
              >
                Inicia sesión
              </button>
            </>
          )}
        </p>
      </form>
    </div>
  );
}
