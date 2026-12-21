import { cpSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const source = fileURLToPath(new URL('../solitaire/assets/cards/', import.meta.url));
const destination = fileURLToPath(new URL('./ui/assets/cards/', import.meta.url));
mkdirSync(destination, { recursive: true });
cpSync(source, destination, { recursive: true });
console.log('Prepared shared classic card artwork.');
