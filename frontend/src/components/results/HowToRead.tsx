const POINTS = [
  ['Positive (+)', 'The word raises this emotion’s score. The bigger the number, the stronger the push.'],
  ['Negative (−)', 'The word lowers this emotion’s score. It does not mean the word itself is negative or sad.'],
  ['Final score', 'The starting score plus every contribution. The emotion with the highest final score is predicted.'],
  ['Not a probability', 'A score of 0.69 does not mean 69%. Only compare scores within the same message.'],
  ['Not the full meaning', 'This shows how the model calculated its answer, not whether the answer is right.'],
] as const

export function HowToRead() {
  return (
    <dl className="space-y-4 text-sm">
      {POINTS.map(([term, detail]) => (
        <div key={term} className="grid gap-1 sm:grid-cols-[9.5rem_1fr] sm:gap-4">
          <dt className="font-medium">{term}</dt>
          <dd className="text-soft">{detail}</dd>
        </div>
      ))}
    </dl>
  )
}
