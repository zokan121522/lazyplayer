import { Route, Routes } from 'react-router';
import Navbar from './components/Navbar';
import{ AuthProvider, useAuth } from './context/AuthContext';
import Convert from './pages/Convert';
import Downloads from './pages/Downloads';
import Home from './pages/Home';
import Login from './pages/Login';
import SettingsPage from './pages/Settings';
import Torrents from './pages/Torrents';
import Webs from './pages/Webs';
import Watch from './pages/Watch';
import WatchDownload from './pages/WatchDownload';
import WatchEpisode from './pages/WatchEpisode';

function AppRoutes() {
  const { user, loading } = useAuth();

  if (loading) {
    return <div className="app-loading">Cargando...</div>;
  }

  if (!user) {
    return <Login />;
  }

  return (
    <div className="app">
      <Navbar />
      <main className="content">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/movies/:id" element={<Home />} />
          <Route path="/series/:id" element={<Home />} />
          <Route path="/watch/:id" element={<Watch />} />
          <Route path="/watch/episode/:id" element={<WatchEpisode />} />
          <Route path="/watch/download/:id" element={<WatchDownload />} />
          <Route path="/downloads" element={<Downloads />} />
          <Route path="/torrents" element={<Torrents />} />
          <Route path="/convert" element={<Convert />} />
          <Route path="/webs" element={<Webs />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  );
}
