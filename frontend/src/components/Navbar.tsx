import { useEffect, useState } from 'react';
import { NavLink } from 'react-router';
import { useAuth } from '../context/AuthContext';
import SearchBar from './SearchBar';

export default function Navbar() {
  const [solid, setSolid] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const { user, logout } = useAuth();

  useEffect(() => {
    const onScroll = () => setSolid(window.scrollY > 32);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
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
