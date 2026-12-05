import { useMemo, useState } from 'react';
import CodeMirror from '@uiw/react-codemirror';
import { xml } from '@codemirror/lang-xml';
import { EditorView } from '@codemirror/view';
import { AlertTriangle, Braces, Check, Copy, Search, WandSparkles } from 'lucide-react';
import { Button, IconButton } from './ui';
import { useStudio } from '../store/useStudio';
import { copyText } from '../engines/export';
import { formatSvg, isValidSvg } from '../store/editor';

export function CodePane() {
  const {
    rawOutput,
    previewSvg,
    finalSvg,
    recordCodeEdit,
    validation,
    status,
    theme,
    notify,
  } = useStudio();
  const [find, setFind] = useState('');
  const [replace, setReplace] = useState('');
  const [showFind, setShowFind] = useState(false);

  const streaming = ['generating', 'connecting', 'queued', 'continuing'].includes(status);
  const source = finalSvg || (streaming ? rawOutput : previewSvg);
  const valid = useMemo(() => isValidSvg(source), [source]);

  const editorTheme = useMemo(
    () =>
      EditorView.theme(
        {
          '&': { height: '100%', fontSize: '13px', backgroundColor: 'var(--canvas)', color: 'var(--ink)' },
          '.cm-scroller': { fontFamily: "'JetBrains Mono', ui-monospace, monospace", lineHeight: '1.55' },
          '.cm-content': { caretColor: 'var(--accent)' },
          '.cm-gutters': { backgroundColor: 'var(--panel)', color: 'var(--muted)', borderRight: '1px solid var(--border)' },
          '.cm-activeLine': { backgroundColor: 'var(--surface)' },
          '.cm-activeLineGutter': { backgroundColor: 'var(--surface)' },
          '.cm-selectionBackground': { backgroundColor: 'var(--selection) !important' },
          '&.cm-focused .cm-cursor': { borderLeftColor: 'var(--accent)' },
        },
        { dark: theme === 'dark' },
      ),
    [theme],
  );

  const doReplaceAll = () => {
    if (!find || streaming) return;
    const next = source.split(find).join(replace);
    recordCodeEdit(next);
    notify('success', `Replaced ${source.split(find).length - 1} occurrence(s)`);
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-10 shrink-0 items-center gap-1 border-b border-border px-2">
        <IconButton label="Find and replace" active={showFind} onClick={() => setShowFind((value) => !value)}>
          <Search size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton
          label="Format document"
          disabled={streaming || !source}
          onClick={() => {
            recordCodeEdit(formatSvg(source));
            notify('success', 'Document formatted');
          }}
        >
          <WandSparkles size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton label="Copy source" onClick={() => void copyText(source)} disabled={!source}>
          <Copy size={16} strokeWidth={1.75} />
        </IconButton>
        <div className="mx-1 h-4 w-px bg-border" />
        <span className="flex items-center gap-2 text-caption text-muted">
          {!source ? (
            <Braces size={16} strokeWidth={1.75} className="text-muted" />
          ) : valid ? (
            <Check size={16} strokeWidth={1.75} className="text-success" />
          ) : (
            <AlertTriangle size={16} strokeWidth={1.75} className="text-warning" />
          )}
          {!source ? 'No document' : valid ? 'well-formed XML' : 'incomplete XML'}
        </span>
        {streaming && <span className="ml-auto text-micro text-warning">read-only while generating</span>}
        <span className="ml-auto text-micro text-muted vs-numeric">{source.length.toLocaleString()} chars</span>
      </div>

      {showFind && (
        <div className="flex shrink-0 items-center gap-2 border-b border-border bg-panel px-3 py-2">
          <input className="vs-input max-w-[200px]" placeholder="Find" value={find} onChange={(event) => setFind(event.target.value)} />
          <input className="vs-input max-w-[200px]" placeholder="Replace" value={replace} onChange={(event) => setReplace(event.target.value)} />
          <Button size="sm" onClick={doReplaceAll} disabled={streaming || !find}>Replace all</Button>
          <IconButton label="Close find" onClick={() => setShowFind(false)}><Braces size={16} strokeWidth={1.75} /></IconButton>
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-hidden">
        <CodeMirror
          value={source}
          height="100%"
          extensions={[xml(), editorTheme, EditorView.lineWrapping]}
          theme="none"
          readOnly={streaming}
          editable={!streaming}
          onChange={(value) => {
            if (!streaming && value !== source) recordCodeEdit(value);
          }}
          basicSetup={{
            lineNumbers: true,
            foldGutter: false,
            highlightActiveLine: true,
            highlightActiveLineGutter: true,
            autocompletion: true,
            bracketMatching: true,
            closeBrackets: true,
            searchKeymap: false,
          }}
        />
      </div>

      {validation && validation.issues.length > 0 && (
        <div className="max-h-28 shrink-0 overflow-y-auto border-t border-border bg-panel px-3 py-2">
          {validation.issues.slice(0, 20).map((issue, index) => (
            <p key={`${issue.code}-${index}`} className={`text-micro ${issue.severity === 'error' ? 'text-danger' : 'text-warning'}`}>
              {issue.code}: {issue.message}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
