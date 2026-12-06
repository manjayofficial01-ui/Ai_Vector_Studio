import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles/index.css';

// Hosted demo builds receive a public API token at build time. The desktop
// shell keeps using its isolated preload token instead.
const hostedToken = import.meta.env.VITE_PUBLIC_API_TOKEN;
if (hostedToken) {
  (window as unknown as { __VECTOR_STUDIO_TOKEN__?: string }).__VECTOR_STUDIO_TOKEN__ =
    String(hostedToken);
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
