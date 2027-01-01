import { ArrowUpRight, Cable, Monitor, ShieldCheck } from 'lucide-react'

const examples = [
  { icon: Monitor, question: 'What is the native resolution of the VP2768A?' },
  { icon: Cable, question: 'Compare the maximum USB-C charging power in watts for VG2456 and VG2456a.' },
  { icon: ShieldCheck, question: 'What is the warranty period for my VP2768A?' },
]

export default function Welcome({ onAsk, disabled }: { onAsk: (text: string) => void; disabled: boolean }) {
  return (
    <div className="mt-5 grid gap-2.5 sm:grid-cols-3">
      {examples.map(({ icon: Icon, question }) => (
        <button
          key={question}
          onClick={() => onAsk(question)}
          disabled={disabled}
          className="group flex items-center gap-3 rounded-2xl border border-line p-4 text-left text-sm transition hover:border-blue-300 hover:bg-blue-50/40 sm:items-start sm:flex-col sm:gap-4"
        >
          <span className="contents sm:flex sm:w-full sm:justify-between">
            <Icon size={19} className="text-accent" />
            <ArrowUpRight size={16} className="order-3 text-gray-400 group-hover:text-accent" />
          </span>
          <span className="flex-1 font-medium leading-5">{question}</span>
        </button>
      ))}
    </div>
  )
}
