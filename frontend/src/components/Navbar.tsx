import { useEffect, useState } from 'react';
import { NavLink, useNavigate } from 'react-router';
import { useAuth } from '../context/AuthContext';
import { api } from '../api/client';
import SearchBar from './SearchBar';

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
        LazyPlayer
      </NavLink>
      <nav className="navbar__links">
        <NavLink to="/" end className="navbar__link">
          Home
        </NavLink>
        <NavLink to="/downloads" className="navbar__link">
          Descargas
        </NavLink>
        <NavLink to="/settings" className="navbar__link">
          Ajustes
        </NavLink>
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
            {activity.count > 1 ? `${activity.count} descargando` : 'Descargando'}
            {activity.percent != null && ` · ${activity.percent}%`}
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
