import { defineConfig } from 'vite';

// Relative URLs work on both a local preview and GitHub Pages' repository subpath.
export default defineConfig({ base: './', build: { target: 'es2022' } });
