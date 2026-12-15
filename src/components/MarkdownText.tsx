import React from 'react';

function formatLatexMath(expr: string): string {
  let out = expr.trim();
  // Fractions: \frac{a}{b} -> (a)/(b) or a/b when simple
  for (let i = 0; i < 3; i++) {
    out = out.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, (_m, a: string, b: string) => {
      const cleanA = /^[a-zA-Z0-9]+$/.test(a.trim()) ? a.trim() : `(${a.trim()})`;
      const cleanB = /^[a-zA-Z0-9]+$/.test(b.trim()) ? b.trim() : `(${b.trim()})`;
      return `${cleanA}/${cleanB}`;
    });
  }
  out = out
    .replace(/\\sqrt\{([^{}]+)\}/g, '√($1)')
    .replace(/\\sqrt\s+/g, '√')
    .replace(/\\left\(/g, '(')
    .replace(/\\right\)/g, ')')
    .replace(/\\left\[/g, '[')
    .replace(/\\right\]/g, ']')
    .replace(/\\left\|/g, '|')
    .replace(/\\right\|/g, '|')
    .replace(/\\times/g, '×')
    .replace(/\\div/g, '÷')
    .replace(/\\cdot/g, '·')
    .replace(/\\pm/g, '±')
    .replace(/\\le(?:q)?/g, '≤')
    .replace(/\\ge(?:q)?/g, '≥')
    .replace(/\\neq/g, '≠')
    .replace(/\\approx/g, '≈')
    .replace(/\\infty/g, '∞')
    .replace(/\\pi/g, 'π')
    .replace(/\\theta/g, 'θ')
    .replace(/\\alpha/g, 'α')
    .replace(/\\beta/g, 'β')
    .replace(/\\gamma/g, 'γ')
    .replace(/\\delta/g, 'δ')
    .replace(/\\lambda/g, 'λ')
    .replace(/\\sigma/g, 'σ')
    .replace(/\\mu/g, 'μ')
    .replace(/\\sum/g, '∑')
    .replace(/\\int/g, '∫')
    .replace(/\\rightarrow|\\to/g, '→')
    .replace(/\\implies/g, '⇒')
    .replace(/\\iff/g, '⇔')
    .replace(/\\therefore/g, '∴')
    .replace(/\\because/g, '∵')
    .replace(/\\degree|\^\\circ/g, '°')
    .replace(/\\text\{([^{}]+)\}/g, '$1')
    .replace(/\\mathbf\{([^{}]+)\}/g, '$1')
    .replace(/\^\{([^{}]+)\}/g, '^($1)')
    .replace(/_\{([^{}]+)\}/g, '_$1')
    .replace(/\\([a-zA-Z]+)/g, '$1')
    .replace(/[{}]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  return out;
}

function renderInline(text: string): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  const regex = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`|\$[^$\n]+\$)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith('**') && token.endsWith('**')) {
      parts.push(
        <strong key={key++} className="font-semibold text-slate-900">
          {token.slice(2, -2)}
        </strong>
      );
    } else if (token.startsWith('*') && token.endsWith('*')) {
      parts.push(
        <em key={key++} className="italic text-slate-800">
          {token.slice(1, -1)}
        </em>
      );
    } else if (token.startsWith('`') && token.endsWith('`')) {
      parts.push(
        <code
          key={key++}
          className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-900 font-mono text-[0.88em]"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith('$') && token.endsWith('$')) {
      parts.push(
        <span
          key={key++}
          className="px-1.5 py-0.5 rounded bg-blue-50/70 text-slate-900 font-mono text-[0.92em]"
        >
          {formatLatexMath(token.slice(1, -1))}
        </span>
      );
    }
    lastIndex = regex.lastIndex;
  }
  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

function parseTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '');
  return trimmed.split('|').map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  return /^\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$/.test(trimmed);
}

export const MarkdownText: React.FC<{ content: string }> = ({ content }) => {
  // Split out fenced code blocks and $$...$$ display math blocks
  const blocks = content.split(/(```[\s\S]*?```|\$\$[\s\S]*?\$\$)/g);

  return (
    <div className="space-y-2.5 text-[15px] leading-relaxed text-slate-800 break-words">
      {blocks.map((block, bIdx) => {
        if (block.startsWith('```') && block.endsWith('```')) {
          const inner = block.slice(3, -3).replace(/^\w*\n/, '');
          return (
            <pre
              key={bIdx}
              className="p-3.5 rounded-xl bg-slate-900 text-slate-100 font-mono text-xs overflow-x-auto leading-relaxed"
            >
              <code>{inner.trimEnd()}</code>
            </pre>
          );
        }

        if (block.startsWith('$$') && block.endsWith('$$')) {
          const inner = block.slice(2, -2);
          return (
            <div
              key={bIdx}
              className="px-4 py-2.5 rounded-xl bg-slate-50 border border-slate-200 font-mono text-sm text-slate-900 overflow-x-auto text-center"
            >
              {formatLatexMath(inner)}
            </div>
          );
        }

        const lines = block.split('\n');
        const elements: React.ReactNode[] = [];
        let listBuffer: { ordered: boolean; items: string[] } | null = null;
        let i = 0;

        const flushList = (keyPrefix: string) => {
          if (!listBuffer) return;
          const Tag = listBuffer.ordered ? 'ol' : 'ul';
          elements.push(
            <Tag
              key={`${keyPrefix}-list`}
              className={`pl-5 space-y-1.5 ${listBuffer.ordered ? 'list-decimal' : 'list-disc'}`}
            >
              {listBuffer.items.map((item, idx) => (
                <li key={idx} className="leading-relaxed">
                  {renderInline(item)}
                </li>
              ))}
            </Tag>
          );
          listBuffer = null;
        };

        while (i < lines.length) {
          const line = lines[i].trimEnd();

          // Check Markdown Table: current line has pipes and next line is separator
          if (
            line.includes('|') &&
            i + 1 < lines.length &&
            isTableSeparator(lines[i + 1])
          ) {
            flushList(`${bIdx}-${i}`);
            const headers = parseTableRow(line);
            i += 2; // skip header & separator
            const rows: string[][] = [];
            while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
              rows.push(parseTableRow(lines[i]));
              i += 1;
            }
            elements.push(
              <div key={`${bIdx}-tbl-${i}`} className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="bg-slate-50 text-slate-700 font-semibold border-b border-slate-200">
                    <tr>
                      {headers.map((h, hIdx) => (
                        <th key={hIdx} className="px-3 py-2 whitespace-nowrap">
                          {renderInline(h)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {rows.map((r, rIdx) => (
                      <tr key={rIdx}>
                        {headers.map((_, cIdx) => (
                          <td key={cIdx} className="px-3 py-2 text-slate-700">
                            {renderInline(r[cIdx] || '')}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
            continue;
          }

          const orderedMatch = line.match(/^\s*\d+\.\s+(.*)$/);
          const bulletMatch = line.match(/^\s*[-*•]\s+(.*)$/);

          if (orderedMatch) {
            if (!listBuffer || !listBuffer.ordered) {
              flushList(`${bIdx}-${i}`);
              listBuffer = { ordered: true, items: [] };
            }
            listBuffer.items.push(orderedMatch[1]);
            i += 1;
            continue;
          }
          if (bulletMatch) {
            if (!listBuffer || listBuffer.ordered) {
              flushList(`${bIdx}-${i}`);
              listBuffer = { ordered: false, items: [] };
            }
            listBuffer.items.push(bulletMatch[1]);
            i += 1;
            continue;
          }

          flushList(`${bIdx}-${i}`);

          if (!line.trim()) {
            i += 1;
            continue;
          }

          if (line.startsWith('### ')) {
            elements.push(
              <h4 key={`${bIdx}-${i}`} className="text-sm font-semibold text-slate-900 pt-1">
                {renderInline(line.slice(4))}
              </h4>
            );
          } else if (line.startsWith('## ')) {
            elements.push(
              <h3 key={`${bIdx}-${i}`} className="text-base font-semibold text-slate-900 pt-1">
                {renderInline(line.slice(3))}
              </h3>
            );
          } else if (line.startsWith('# ')) {
            elements.push(
              <h2 key={`${bIdx}-${i}`} className="text-lg font-semibold text-slate-900 pt-1">
                {renderInline(line.slice(2))}
              </h2>
            );
          } else {
            elements.push(<p key={`${bIdx}-${i}`}>{renderInline(line)}</p>);
          }
          i += 1;
        }

        flushList(`${bIdx}-end`);
        return <React.Fragment key={bIdx}>{elements}</React.Fragment>;
      })}
    </div>
  );
};
