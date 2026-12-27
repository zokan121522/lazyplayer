import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../api/client';
import PasswordCard from '../components/PasswordCard';
import StorageCard from '../components/StorageCard';
import type {
  AnalysisIssue,
  AnalysisResult,
  ScanResult,
  Settings,
} from '../types/movie';

const ISSUE_TYPE_LABELS: Record<AnalysisIssue['type'], string> = {
  typo: 'Typos',
  duplicate: 'Duplicado',
  title_mismatch: 'Título distinto',
  year_mismatch: 'Año distinto',
  site_token: 'Texto extra',
  junk: 'Basura',
};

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

  // Naming analysis
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [analysisBusy, setAnalysisBusy] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [renameBusy, setRenameBusy] = useState<string | null>(null);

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

  const runAnalysis = async () => {
    setAnalysisBusy(true);
    setAnalysis(null);
    setAnalysisError(null);
    try {
      setAnalysis(await api.getAnalysis());
    } catch {
      setAnalysisError('El análisis falló. ¿Está el backend activo?');
    } finally {
      setAnalysisBusy(false);
    }
  };

  const rename = async (issue: AnalysisIssue) => {
    const target = issue.suggested_name;
    if (!target) return;
    if (
      !window.confirm(
        `¿Renombrar "${issue.current_name}" a "${target}"?\n\n${issue.path}`,
      )
    ) {
      return;
    }
    setRenameBusy(issue.path);
    setAnalysisError(null);
    try {
      await api.renameMedia(issue.path, target);
      // Refresca la lista: el issue corregido debe desaparecer.
      setAnalysis(await api.getAnalysis());
    } catch (err) {
      setAnalysisError(
        err instanceof Error
          ? err.message
          : 'No se pudo renombrar el archivo.',
      );
    } finally {
      setRenameBusy(null);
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
      </form>

      <section className="settings__card">
        <h2 className="settings__section">Mantenimiento</h2>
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

        <h3 className="settings__subsection">Análisis de nombres</h3>
        <p className="settings__note">
          Detecta errores de nomenclatura (typos, duplicados, texto extra) en
          los directorios. Puedes corregir los nombres directamente en disco
          desde aquí.
        </p>
        <div className="settings__actions">
          <button
            className="btn btn--ghost"
            type="button"
            disabled={analysisBusy || renameBusy !== null}
            onClick={() => void runAnalysis()}
          >
            {analysisBusy ? 'Analizando…' : 'Analizar nombres'}
          </button>
        </div>
        {analysisError && <p className="settings__error">{analysisError}</p>}
      </section>

      <PasswordCard />

      <StorageCard />

      {analysis && (
          <section className="settings__card settings__card--wide">
            <p className="settings__result">
              {analysis.count === 0
                ? 'Sin incidencias. Todo correcto.'
                : `${analysis.count} incidencia${analysis.count === 1 ? '' : 's'} detectada${analysis.count === 1 ? '' : 's'}.`}
            </p>
            {analysis.count > 0 && (
              <ul className="settings__issues">
                {analysis.issues.map((issue) => (
                  <li
                    key={issue.path}
                    className={`settings__issue settings__issue--${issue.kind}`}
                  >
                    <div className="settings__issue-head">
                      <span className="settings__issue-kind">
                        {issue.kind === 'movie' ? 'Película' : 'Serie'}
                      </span>
                      <span className="settings__issue-type">
                        {ISSUE_TYPE_LABELS[issue.type]}
                      </span>
                    </div>
                    <p className="settings__issue-path">{issue.path}</p>
                    <p className="settings__issue-names">
                      <span className="settings__issue-current">
                        {issue.current_name}
                      </span>
                      {issue.suggested_name && (
                        <>
                          <span className="settings__issue-arrow">→</span>
                          <span className="settings__issue-suggested">
                            {issue.suggested_name}
                          </span>
                        </>
                      )}
                    </p>
                    {issue.detail && (
                      <p className="settings__issue-detail">{issue.detail}</p>
                    )}
                    {issue.type === 'duplicate' && issue.matches.length > 0 && (
                      <p className="settings__issue-detail">
                        Coincide con: {issue.matches.join(', ')}
                      </p>
                    )}
                    <div className="settings__issue-action">
                      {issue.suggested_name ? (
                        <button
                          className="btn btn--ghost btn--sm"
                          type="button"
                          disabled={renameBusy !== null}
                          onClick={() => void rename(issue)}
                        >
                          {renameBusy === issue.path
                            ? 'Renombrando…'
                            : 'Renombrar'}
                        </button>
                      ) : (
                        <span className="settings__issue-manual">
                          Corrección manual
                        </span>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
      )}
    </div>
  );
}
