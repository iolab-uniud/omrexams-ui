export default function AnswerBubbles({ choices, value, onChange, recognized = [] }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {[...choices].map(choice => (
        <label className="inline-flex cursor-pointer" key={choice}>
          <input type="checkbox" className="peer sr-only" checked={Boolean(value?.includes(choice))}
            onChange={(event) => {
              const current = value || '';
              onChange(event.target.checked ? current + choice : current.replace(choice, '') || undefined);
            }} />
          <span className={`grid size-9 place-items-center rounded-full border-2 font-medium hover:bg-purple-50 peer-checked:bg-purple-700 peer-checked:font-bold peer-checked:text-white peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-purple-700 ${
            recognized.includes(choice)
              ? 'border-blue-600 text-blue-800'
              : 'border-purple-700 text-purple-800'
          }`}>{choice}</span>
        </label>
      ))}
      <label className="inline-flex gap-1">
        <input type="checkbox" checked={value === ''} onChange={(event) =>
          onChange(event.target.checked ? '' : undefined)} />In bianco
      </label>
    </div>
  );
}
