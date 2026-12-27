import { useEffect, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router';
import { useAuth } from '../context/AuthContext';
import { api } from '../api/client';
import SearchBar from './SearchBar';
// Route, label and line icon (the icon only shows in the phone's bottom bar).
const LINKS = [
  ['/', 'Inicio', 'M3 11l9-8 9 8v10h-6v-6H9v6H3z'],
  ['/downloads', 'Descargas', 'M12 4v11M7 11l5 5 5-5M4 20h16'],
  ['/torrents', 'Torrents', 'M5 3v9a7 7 0 0014 0V3h-5v9a2 2 0 01-4 0V3zM5 8h5M14 8h5'],
  ['/convert', 'Convertir', 'M4 8a8 8 0 0114-3l2 2M20 3v4h-4M20 16a8 8 0 01-14 3l-2-2M4 21v-4h4'],
];

interface DownloadActivity {
  count: number;
  percent: number | null; // null while everything is still queued (no % yet)
}

export default function Navbar() {
  const [solid, setSolid] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [activity, setActivity] = useState<DownloadActivity | null>(null);
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    const onScroll = () => setSolid(window.scrollY > 32);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Global download indicator: poll while any download is pending or in
  // flight, so the user can see from any page that something is downloading.
  useEffect(() => {
    let timer: number | undefined;
    let cancelled = false;

    const poll = async () => {
      let downloads: Awaited<ReturnType<typeof api.listYoutubeDownloads>>;
      try {
        downloads = await api.listYoutubeDownloads();
      } catch {
        return; // keep the previous state; transient network errors are fine
      }
      if (cancelled) return;
      const inFlight = downloads.filter(
        (d) => d.status === 'pending' || d.status === 'downloading',
      );
      if (inFlight.length === 0) {
        setActivity(null);
        return;
      }
      const withProgress = inFlight.filter((d) => d.progress_percent > 0);
      const percent =
        withProgress.length > 0
          ? Math.round(
              withProgress.reduce((sum, d) => sum + d.progress_percent, 0) /
                withProgress.length,
            )
          : null;
      setActivity({ count: inFlight.length, percent });
      timer = window.setTimeout(poll, 3000);
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, []);

  return (
    <header className={`navbar${solid ? ' navbar--solid' : ''}`}>
      <NavLink to="/" className="navbar__brand">
        <img src="/logo.png" alt="" />
        <span>
          <b>Lazy</b>Player
        </span>
      </NavLink>
      <nav className="navbar__links">
        {LINKS.map(([to, label, icon]) => (
          <NavLink key={to} to={to} end={to === '/'} className="navbar__link">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d={icon} />
            </svg>
            {label}
          </NavLink>
        ))}
      </nav>
      {activity && (
        <button
          type="button"
          className="navbar__downloads"
          aria-label={`Descargando ${activity.count} elementos`}
          onClick={() => navigate('/downloads')}
        >
          <span className="navbar__downloads-spinner" aria-hidden="true" />
          <span>
            <span className="navbar__downloads-text">
              {activity.count > 1 ? `${activity.count} descargando` : 'Descargando'}
              {activity.percent != null && ' · '}
            </span>
            {activity.percent != null && `${activity.percent}%`}
          </span>
        </button>
      )}
      <div className="navbar__actions">
        <SearchBar />
        <div className="navbar__profile">
          <button
            type="button"
            className="navbar__avatar"
            aria-label="Menú de usuario"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {user?.username.charAt(0).toUpperCase() ?? '?'}
          </button>
          {menuOpen && (
            <div className="navbar__menu">
              <span className="navbar__menu-user">{user?.username}</span>
              <Link to="/webs" className="navbar__menu-item" onClick={() => setMenuOpen(false)}>
                Mis webs
              </Link>
              <Link to="/settings" className="navbar__menu-item" onClick={() => setMenuOpen(false)}>
                Ajustes
              </Link>
              <button
                type="button"
                className="navbar__menu-item"
                onClick={logout}
              >
                Cerrar sesión
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
