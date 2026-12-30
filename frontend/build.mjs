// Bundles the panels into ../components/panels, which is committed so the app itself needs no Node.
import {build} from 'esbuild';
import {readFileSync, writeFileSync} from 'node:fs';
const out = process.argv[2] || '../components/panels';
await build({entryPoints: ['panels.jsx'], bundle: true, minify: true, format: 'iife', jsx: 'automatic', outdir: out,
  define: {'process.env.NODE_ENV': '"production"'}, loader: {'.woff2': 'file'}, assetNames: 'fonts/[name]', legalComments: 'linked', logLevel: 'info'});
// Light values of the tokens that the Streamlit page around the panels also uses
const css = readFileSync('signalsense.css', 'utf8');
const names = ['color-accent', 'color-on-accent', 'color-text-primary', 'color-text-secondary', 'color-background-body', 'color-background-card',
  'color-border', 'color-border-control', 'radius-element', 'radius-container'];
const value = n => { const m = css.match(new RegExp(`--${n}: ([^;]+);`)); if (!m) throw Error(n); return m[1].replace(/^light-dark\((.+?), (?:[^,()]|\([^)]*\))+\)$/, '$1'); };
writeFileSync(out + '/tokens.css', `:root {\n${names.map(n => `  --${n}: ${value(n)};`).join('\n')}\n}\n`);
