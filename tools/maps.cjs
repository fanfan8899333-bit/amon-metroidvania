// Extract only literal map tables. Never execute module code during export.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const fromProject = createRequire(path.resolve(process.argv[2], 'qa/tools/package.json'));
const {parse} = fromProject('acorn');

function literal(n) {
  if (n?.type === 'Identifier' && n.name === 'G') return ground;
  if (!n) throw new Error('Sparse array in map data');
  if (n.type === 'Literal' && !n.regex && !n.bigint) return n.value;
  if (n.type === 'UnaryExpression' && n.operator === '-' && typeof n.argument.value === 'number')
    return -n.argument.value;
  if (n.type === 'ArrayExpression') return n.elements.map(literal);
  if (n.type === 'ObjectExpression') {
    const result = Object.create(null);
    for (const p of n.properties) {
      if (p.type !== 'Property' || p.kind !== 'init' || p.computed || p.method || p.shorthand)
        throw new Error('Expected plain map data');
      const key = p.key.type === 'Identifier' ? p.key.name : literal(p.key);
      if (key === '__proto__' || Object.hasOwn(result, key)) throw new Error('Ambiguous key: ' + key);
      result[key] = literal(p.value);
    }
    return result;
  }
  throw new Error('Non-literal expression ' + n.type);
}
const output = {};
const seen = new Set();
const ground = Number(process.argv[3]);
if (!Number.isFinite(ground)) throw new Error('Missing ground coordinate');
for (const [name, src] of Object.entries(JSON.parse(fs.readFileSync(0, 'utf8')))) {
  const tables = Object.create(null);
  for (const statement of parse(src, {ecmaVersion: 'latest'}).body) {
    if (statement.type !== 'VariableDeclaration' || statement.kind !== 'const')
      throw new Error('Executable statement in ' + name);
    for (const d of statement.declarations) {
      if (d.id.type !== 'Identifier' || seen.has(d.id.name)) throw new Error('Ambiguous data in ' + name);
      seen.add(d.id.name);
      tables[d.id.name] = literal(d.init);
    }
  }
  output[name] = tables;
}
// Catch any number or other value that would change when converted to JSON.
const json = JSON.stringify(output, (k, v) => {
  if (Object.is(v, -0)) return JSON.rawJSON('-0.0');
  if (v === undefined || (typeof v === 'number' && (!Number.isFinite(v))))
    throw new Error('Non-JSON value at ' + k);
  return v;
});
process.stdout.write(json);

