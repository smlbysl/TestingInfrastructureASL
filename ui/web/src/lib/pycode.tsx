import React from 'react';

/** Python kaynağı için küçük, bağımlılıksız renklendirme ve "yalnızca bu test" kesiti (Tests & Steps). */

const KEYWORDS = new Set(
  ('False None True and as assert async await break class continue def del elif else except finally for from global ' +
    'if import in is lambda nonlocal not or pass raise return try while with yield match case').split(' ')
);
const BUILTINS = new Set('self cls print len range int float str bool list dict set tuple isinstance super'.split(' '));

type Tok = { text: string; cls: string };

const TOKEN = new RegExp(
  [
    String.raw`(?<comment>#[^\n]*)`,
    String.raw`(?<string>[rRbBuUfF]{0,2}(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:[^"\\\n]|\\.)*"?|'(?:[^'\\\n]|\\.)*'?))`,
    String.raw`(?<deco>@[A-Za-z_][\w.]*)`,
    String.raw`(?<number>\b(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d*)?(?:[eE][-+]?\d+)?)\b)`,
    String.raw`(?<word>[A-Za-z_]\w*)`,
  ].join('|'),
  'g'
);

const CLS = {
  comment: 'text-slate-500 italic',
  string: 'text-emerald-300',
  deco: 'text-amber-300',
  number: 'text-orange-300',
  keyword: 'text-violet-300 font-semibold',
  builtin: 'text-sky-300',
  defname: 'text-yellow-200 font-semibold',
  plain: 'text-slate-100',
};

function tokenize(src: string): Tok[] {
  const out: Tok[] = [];
  let last = 0;
  let prevWord = '';
  for (const m of src.matchAll(TOKEN)) {
    const i = m.index ?? 0;
    if (i > last) out.push({ text: src.slice(last, i), cls: CLS.plain });
    const g = m.groups || {};
    let cls = CLS.plain;
    if (g.comment) cls = CLS.comment;
    else if (g.string) cls = CLS.string;
    else if (g.deco) cls = CLS.deco;
    else if (g.number) cls = CLS.number;
    else if (g.word) {
      if (prevWord === 'def' || prevWord === 'class') cls = CLS.defname;
      else if (KEYWORDS.has(g.word)) cls = CLS.keyword;
      else if (BUILTINS.has(g.word)) cls = CLS.builtin;
    }
    out.push({ text: m[0], cls });
    prevWord = g.word ? g.word : /^\s*$/.test(m[0]) ? prevWord : '';
    last = i + m[0].length;
  }
  if (last < src.length) out.push({ text: src.slice(last), cls: CLS.plain });
  return out;
}

const indentOf = (s: string) => s.length - s.trimStart().length;

/** Testin satır aralığı (1'den): dekoratörleri dahil "def"ten girintisi bitene kadar. Bulunamazsa null. */
export function testRange(code: string, line?: number | null): { start: number; end: number } | null {
  if (!code || !line) return null;
  const lines = code.split('\n');
  let def = line - 1;
  while (def < lines.length && /^\s*@/.test(lines[def])) def++;           // dekoratör satırından def'e
  if (def >= lines.length || !/^\s*(async\s+)?def\s/.test(lines[def])) return null;
  const ind = indentOf(lines[def]);
  let start = def;
  while (start > 0 && /^\s*@/.test(lines[start - 1]) && indentOf(lines[start - 1]) === ind) start--;
  let end = def;
  let open = 0;                                                            // çok satırlı imza ( ... )
  for (let i = def; i < lines.length; i++) {
    const s = lines[i];
    if (i > def && open <= 0 && s.trim() && indentOf(s) <= ind) break;
    if (s.trim()) end = i;
    open += (s.match(/[([{]/g) || []).length - (s.match(/[)\]}]/g) || []).length;
  }
  return { start: start + 1, end: end + 1 };
}

/** Satır numaralı, renkli, salt okunur kod. `first` ilk satırın dosyadaki numarası. */
export const PyCode: React.FC<{ code: string; first?: number }> = ({ code, first = 1 }) => {
  const toks = tokenize(code);
  const n = code.split('\n').length;
  return (
    <div className="flex-1 min-h-0 flex overflow-auto">
      <div
        aria-hidden="true"
        className="w-14 py-4 pr-3 text-right select-none font-mono text-xs leading-6 text-slate-500 bg-[#0A0E14] border-r border-slate-800/80 tabular-nums shrink-0"
      >
        {Array.from({ length: n }, (_, i) => (
          <div key={i}>{first + i}</div>
        ))}
      </div>
      <pre className="flex-1 m-0 p-4 font-mono text-xs leading-6 whitespace-pre">
        {toks.map((t, i) => (
          <span key={i} className={t.cls}>
            {t.text}
          </span>
        ))}
      </pre>
    </div>
  );
};
