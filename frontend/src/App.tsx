import { Route, Routes, Link } from 'react-router-dom';
import Home from './pages/Home';

export default function App() {
  return (
    <div className="app">
      <header className="navbar">
        <Link to="/" className="navbar__brand">
          LazyPlayer
        </Link>
      </header>
      <main className="content">
        <Routes>
          <Route path="/" element={<Home />} />
        </Routes>
      </main>
    </div>
  );
}
