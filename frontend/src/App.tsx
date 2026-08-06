import { Route, Routes, Link } from 'react-router-dom';
import Home from './pages/Home';
import MovieDetail from './pages/MovieDetail';
import Watch from './pages/Watch';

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
          <Route path="/movies/:id" element={<MovieDetail />} />
          <Route path="/watch/:id" element={<Watch />} />
        </Routes>
      </main>
    </div>
  );
}
