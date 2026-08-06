import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../api/client';
import type { ScanResult, Settings } from '../types/movie';

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [moviesDir, setMoviesDir] = useState('');
  const [seriesDir, setSeriesDir] = useState('');
  const [language, setLanguage] = useState('es-ES');
  const [tmdbKey, setTmdbKey] = useState('');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Library actions
  const [busy, setBusy] = useState<'scan' | 'enrich' | null>(null);
  const [result, setResult] = useState<ScanResult | null>(null);

  useEffect(() => {
    api
      .getSettings()
      .then((s) => {
        setSettings(s);
        setMoviesDir(s.movies_dir);
        setSeriesDir(s.series_dir);
        setLanguage(s.language);
      })
      .catch(() => setError('No se pudo cargar la configuración.'));
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaved(false);
    setError(null);
    try {
      const updated = await api.updateSettings({
        movies_dir: moviesDir.trim(),
        series_dir: seriesDir.trim(),
        language,
        tmdb_api_key: tmdbKey.trim() || null,
      });
      setSettings(updated);
      setTmdbKey('');
      setSaved(true);
    } catch {
      setError('No se pudieron guardar los ajustes.');
    } finally {
      setSaving(false);
    }
  };

  const run = async (kind: 'scan' | 'enrich') => {
    setBusy(kind);
    setResult(null);
    setError(null);
    try {
      const res =
        kind === 'scan' ? await api.scanLibrary() : await api.enrichLibrary();
      setResult(res);
    } catch {
      setError(
        kind === 'scan'
          ? 'El escaneo falló. ¿Está el backend activo?'
          : 'El enriquecimiento falló. Comprueba la clave de TMDB.',
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="settings">
      <h1 className="settings__title">Ajustes</h1>

      <form className="settings__card" onSubmit={submit}>
        <h2 className="settings__section">Biblioteca</h2>
        <label className="settings__field">
          <span>Carpeta de películas (relativa a /media)</span>
          <input
            type="text"
            value={moviesDir}
            onChange={(e) => setMoviesDir(e.target.value)}
            placeholder="Movies"
            required
          />
        </label>
        <label className="settings__field">
          <span>Carpeta de series (relativa a /media)</span>
          <input
            type="text"
            value={seriesDir}
            onChange={(e) => setSeriesDir(e.target.value)}
            placeholder="Series"
            required
          />
        </label>
        <label className="settings__field">
          <span>Idioma</span>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
          >
            <option value="es-ES">Español</option>
            <option value="en-US">English</option>
            <option value="fr-FR">Français</option>
          </select>
        </label>

        <h2 className="settings__section">TMDB</h2>
        <label className="settings__field">
          <span>
            API Key{' '}
            {settings?.tmdb_key_set && (
              <em className="settings__hint">(guardada)</em>
            )}
          </span>
          <input
            type="password"
            value={tmdbKey}
            onChange={(e) => setTmdbKey(e.target.value)}
            placeholder={settings?.tmdb_key_set ? '••••••••' : 'Introduce la clave'}
            autoComplete="off"
          />
        </label>

        <div className="settings__actions">
          <button
            className="btn btn--primary"
            type="submit"
            disabled={saving || busy !== null}
          >
            {saving ? 'Guardando…' : 'Guardar ajustes'}
          </button>
          {saved && <span className="settings__saved">✓ Guardado</span>}
        </div>

        <h2 className="settings__section">Biblioteca</h2>
        <p className="settings__note">
          Escanea los directorios configurados y rellena el catálogo. El
          enriquecimiento refresca las carátulas y metadatos desde TMDB.
        </p>
        <div className="settings__actions">
          <button
            className="btn btn--ghost"
            type="button"
            disabled={busy !== null}
            onClick={() => void run('scan')}
          >
            {busy === 'scan' ? 'Escaneando…' : 'Escanear biblioteca'}
          </button>
          <button
            className="btn btn--ghost"
            type="button"
            disabled={busy !== null}
            onClick={() => void run('enrich')}
          >
            {busy === 'enrich' ? 'Enriqueciendo…' : 'Enriquecer (TMDB)'}
          </button>
        </div>
        {result && (
          <p className="settings__result">
            {result.scanned} películas · {result.series} series ·{' '}
            {result.created} nuevas · {result.updated} actualizadas ·{' '}
            {result.episodes_created} episodios
          </p>
        )}
        {error && <p className="settings__error">{error}</p>}
      </form>
    </div>
  );
}
