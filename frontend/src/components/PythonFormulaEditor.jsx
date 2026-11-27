import CodeMirror from '@uiw/react-codemirror';
import { python } from '@codemirror/lang-python';
import { EditorState } from '@codemirror/state';
import { EditorView } from '@codemirror/view';

const extensions = [
  python(),
  EditorState.tabSize.of(4),
  EditorState.changeFilter.of(({ newDoc }) => newDoc.length <= 4096),
  EditorView.contentAttributes.of({
    'aria-labelledby': 'grading-formula-label',
    'aria-describedby': 'grading-inputs',
    spellcheck: 'false',
  }),
];

export default function PythonFormulaEditor({ value, onChange, readOnly }) {
  return (
    <CodeMirror
      value={value}
      onChange={onChange}
      readOnly={readOnly}
      editable={!readOnly}
      indentWithTab={false}
      minHeight="14rem"
      extensions={extensions}
      basicSetup={{ autocompletion: false }}
      className="overflow-hidden rounded border border-gray-300 bg-white text-sm"
    />
  );
}
