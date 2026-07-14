import './index.css'
import { useEffect, useRef, useState } from 'react'
import { MetaBot } from './components/MetaBot'
import type { MetaBotStatus } from './components/MetaBot'

/* ── Intersection Observer hook ── */
function useFadeIn() {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const obs = new IntersectionObserver(
      (entries) => entries.forEach((e) => { if (e.isIntersecting) e.target.classList.add('visible') }),
      { threshold: 0.15, rootMargin: '0px 0px -40px 0px' }
    )
    el.querySelectorAll('.fade-up').forEach((c) => obs.observe(c))
    return () => obs.disconnect()
  }, [])
  return ref
}

/* ── SVG Icons ── */
const icons = {
  search: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-6 h-6">
      <circle cx="11" cy="11" r="8" /><path d="m21 21-4.35-4.35" />
    </svg>
  ),
  brain: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-6 h-6">
      <path d="M12 2a7 7 0 0 1 7 7c0 2.38-1.19 4.47-3 5.74V17a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2v-2.26C6.19 13.47 5 11.38 5 9a7 7 0 0 1 7-7z" />
      <path d="M10 21h4M12 17v4" />
    </svg>
  ),
  chart: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-6 h-6">
      <path d="M3 3v18h18" /><path d="m7 14 4-4 4 4 5-5" />
    </svg>
  ),
  chat: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-6 h-6">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  ),
  file: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-6 h-6">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><polyline points="14,2 14,8 20,8" />
    </svg>
  ),
  zap: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="w-6 h-6">
      <polygon points="13,2 3,14 12,14 11,22 21,10 12,10" />
    </svg>
  ),
  arrow: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-4 h-4 inline-block ml-1">
      <path d="M5 12h14M12 5l7 7-7 7" />
    </svg>
  ),
}

const features = [
  { icon: icons.search, title: '多库并行检索', desc: 'PubMed、EuropePMC、OpenAlex、Crossref、Semantic Scholar，一次覆盖五大数据库' },
  { icon: icons.brain, title: 'AI 语义分流', desc: 'LLM 驱动的标题分流与深度评估，精准过滤噪声，聚焦高相关文献' },
  { icon: icons.chart, title: '可行性报告', desc: 'Go / Revise-Go / No-Go 三级结论，附完整数据支撑与改进建议' },
  { icon: icons.chat, title: '多轮对话', desc: '保持上下文逐步细化选题方向，支持迭代优化检索策略' },
  { icon: icons.file, title: '附件理解', desc: '上传 PDF、图片，AI 提取关键信息辅助决策' },
  { icon: icons.zap, title: '流程可视化', desc: '7 阶段实时进度追踪，每步透明可控' },
]

const steps = ['输入解析', '宽检索', '收紧检索', '去噪', 'Meta 重叠', '摘要抽取', '报告生成']

/* ── Nav ── */
function Nav() {
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 20)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  return (
    <nav className={`sticky top-0 z-50 border-b transition-all duration-300 ${scrolled ? 'border-border-subtle bg-bg-deep/90 backdrop-blur-xl' : 'border-transparent bg-transparent'}`}>
      <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <MetaBot status="idle" size={28} />
          <span className="text-lg font-semibold tracking-tight gradient-text">镜谱 MetaPilot</span>
        </div>
        <div className="hidden md:flex items-center gap-8 text-sm text-text-secondary">
          <a href="#features" className="hover:text-text-primary transition-colors">功能</a>
          <a href="#workflow" className="hover:text-text-primary transition-colors">工作流</a>
          <a href="#demo" className="hover:text-text-primary transition-colors">演示</a>
        </div>
        <a
          href="/app"
          className="px-5 py-2 rounded-lg text-sm font-medium bg-gradient-to-r from-accent-blue to-accent-violet text-white hover:shadow-lg hover:shadow-accent-blue/20 transition-all hover:-translate-y-0.5"
        >
          进入工作台{icons.arrow}
        </a>
      </div>
    </nav>
  )
}

/* ── Hero with MetaBot ── */
function Hero() {
  const [botStatus, setBotStatus] = useState<MetaBotStatus>('idle')

  // Cycle through bot states for demo
  useEffect(() => {
    const statuses: MetaBotStatus[] = ['idle', 'working', 'success', 'idle']
    let i = 0
    const timer = setInterval(() => {
      i = (i + 1) % statuses.length
      setBotStatus(statuses[i])
    }, 3000)
    return () => clearInterval(timer)
  }, [])

  return (
    <section className="relative min-h-[92vh] flex items-center justify-center overflow-hidden">
      <img
        src="/hero_bg.png"
        alt=""
        className="absolute inset-0 w-full h-full object-cover opacity-8 mix-blend-multiply"
        onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }}
      />
      <div className="absolute inset-0 bg-gradient-to-b from-bg-deep/40 via-transparent to-bg-deep" />

      <div className="relative z-10 max-w-4xl mx-auto px-6 text-center">
        {/* MetaBot mascot */}
        <div className="fade-up visible mb-8">
          <MetaBot status={botStatus} size={80} className="mx-auto" />
        </div>

        <div className="fade-up visible">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-border-subtle bg-bg-card/50 text-xs text-text-secondary mb-8">
            <span className="w-1.5 h-1.5 rounded-full bg-accent-mint animate-pulse" />
            多数据库智能检索 · AI 语义分流 · 一键可行性报告
          </div>
        </div>

        <h1 className="fade-up visible text-5xl md:text-7xl font-bold tracking-tight leading-[1.1] mb-6">
          <span className="gradient-text">让 Meta 分析选题</span>
          <br />
          <span className="text-text-primary">从猜测变成科学</span>
        </h1>

        <p className="fade-up visible text-lg md:text-xl text-text-secondary max-w-2xl mx-auto mb-12 leading-relaxed">
          输入研究主题，镜谱自动检索五大学术数据库，通过 AI 语义分流评估文献池质量，生成结构化可行性报告
        </p>

        <div className="fade-up visible flex flex-col sm:flex-row items-center justify-center gap-4 mb-16">
          <a
            href="/app"
            className="group px-8 py-3.5 rounded-xl text-base font-semibold bg-gradient-to-r from-accent-blue to-accent-violet text-white shadow-lg shadow-accent-blue/25 hover:shadow-xl hover:shadow-accent-blue/30 hover:-translate-y-0.5 transition-all flex items-center gap-2"
          >
            开始评估
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-4 h-4 group-hover:translate-x-1 transition-transform">
              <path d="M5 12h14M12 5l7 7-7 7" />
            </svg>
          </a>
          <a
            href="#demo"
            className="px-8 py-3.5 rounded-xl text-base font-medium border border-border-subtle text-text-secondary hover:text-text-primary hover:border-border-accent hover:bg-bg-card/30 transition-all"
          >
            看看效果
          </a>
        </div>

        <div className="fade-up visible flex flex-wrap items-center justify-center gap-6 md:gap-10">
          {['5+ 数据库覆盖', '3 种分析深度', '实时流程追踪'].map((s) => (
            <div key={s} className="flex items-center gap-2 text-sm text-text-muted">
              <span className="w-1 h-1 rounded-full bg-accent-blue" />
              {s}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ── Interactive Demo ── */
function Demo() {
  const ref = useFadeIn()
  const [demoStep, setDemoStep] = useState(0)
  const [botStatus, setBotStatus] = useState<MetaBotStatus>('idle')
  const [inputValue, setInputValue] = useState('')
  const [showResult, setShowResult] = useState(false)

  const exampleTopics = [
    '校园霸凌旁观者干预对小学生亲社会行为的影响',
    '正念冥想对大学生考试焦虑的干预效果',
    'AI 对话机器人作为心理咨询候诊期桥接支持的效果',
  ]

  const runDemo = (topic: string) => {
    setInputValue(topic)
    setShowResult(false)
    setBotStatus('working')
    setDemoStep(0)

    // Simulate pipeline stages
    const timer = setInterval(() => {
      setDemoStep((prev) => {
        if (prev >= 6) {
          clearInterval(timer)
          setBotStatus('success')
          setShowResult(true)
          return prev
        }
        return prev + 1
      })
    }, 600)
  }

  return (
    <section id="demo" className="relative z-10 py-28 md:py-36" ref={ref}>
      <div className="max-w-5xl mx-auto px-6">
        <div className="text-center mb-16">
          <h2 className="fade-up text-3xl md:text-4xl font-bold tracking-tight mb-4">试试看</h2>
          <p className="fade-up text-text-secondary text-lg">点击一个示例主题，看看镜谱如何工作</p>
        </div>

        {/* Example topic chips */}
        <div className="fade-up flex flex-wrap justify-center gap-3 mb-10">
          {exampleTopics.map((t) => (
            <button
              key={t}
              onClick={() => runDemo(t)}
              className="px-4 py-2 rounded-lg text-sm border border-border-subtle text-text-secondary hover:text-text-primary hover:border-accent-blue/40 hover:bg-accent-blue/5 transition-all cursor-pointer"
            >
              {t}
            </button>
          ))}
        </div>

        {/* Demo workspace */}
        <div className="fade-up rounded-2xl border border-border-subtle overflow-hidden shadow-xl shadow-black/5">
          {/* Browser chrome */}
          <div className="flex items-center gap-2 px-4 py-3 bg-bg-card border-b border-border-subtle">
            <span className="w-3 h-3 rounded-full bg-[#ff5f57]" />
            <span className="w-3 h-3 rounded-full bg-[#febc2e]" />
            <span className="w-3 h-3 rounded-full bg-[#28c840]" />
            <span className="ml-3 text-xs text-text-muted font-mono">meta.edisondai.cn/app</span>
          </div>

          <div className="bg-bg-base p-6 md:p-10">
            {/* Input area */}
            <div className="flex items-start gap-4 mb-6">
              <MetaBot status={botStatus} size={44} className="shrink-0 mt-1" />
              <div className="flex-1">
                <div className="rounded-xl border border-border-subtle bg-bg-card/40 p-4">
                  <div className="text-sm text-text-secondary mb-2">研究主题</div>
                  <div className="text-text-primary text-base min-h-[24px]">
                    {inputValue || <span className="text-text-muted">点击上方示例主题开始演示...</span>}
                  </div>
                </div>
              </div>
            </div>

            {/* Pipeline progress */}
            {inputValue && (
              <div className="mb-6">
                <div className="flex gap-1.5 mb-3">
                  {steps.map((s, i) => (
                    <div key={s} className="flex-1 flex flex-col items-center gap-1.5">
                      <div className={`h-1.5 w-full rounded-full transition-all duration-500 ${
                        i < demoStep ? 'bg-accent-blue/60' :
                        i === demoStep && !showResult ? 'bg-accent-mint/60 animate-pulse' :
                        i <= demoStep && showResult ? 'bg-accent-blue/60' :
                        'bg-bg-card'
                      }`} />
                      <span className="text-[10px] text-text-muted hidden md:block">{s}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Result */}
            {showResult && (
              <div className="rounded-xl border border-accent-mint/20 bg-accent-mint/5 p-6 animate-fade-in">
                <div className="flex items-center gap-3 mb-4">
                  <span className="px-3 py-1 rounded-full bg-accent-mint/15 border border-accent-mint/30 text-xs text-accent-mint font-semibold">
                    Go — 建议推进
                  </span>
                  <span className="text-xs text-text-muted">Standard 模式 · 3分12秒</span>
                </div>
                <div className="space-y-2 text-sm text-text-secondary leading-relaxed">
                  <p>检索覆盖 PubMed (127)、EuropePMC (89)、OpenAlex (203)，去重后候选 <span className="text-accent-blue font-medium">284 篇</span></p>
                  <p>严格匹配 <span className="text-accent-blue font-medium">23 篇</span> RCT/准实验，Meta 重叠检测通过</p>
                  <p>建议推进正式检索，预计可纳入 <span className="text-accent-mint font-medium">12-18 篇</span> 进行效应量合并</p>
                </div>
              </div>
            )}

            {/* Empty state */}
            {!inputValue && (
              <div className="text-center py-8 text-text-muted text-sm">
                点击上方示例主题，查看镜谱的工作流程演示
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}

/* ── Features ── */
function Features() {
  const ref = useFadeIn()
  return (
    <section id="features" className="relative z-10 py-28 md:py-36" ref={ref}>
      <div className="max-w-6xl mx-auto px-6">
        <div className="text-center mb-16">
          <h2 className="fade-up text-3xl md:text-4xl font-bold tracking-tight mb-4">核心能力</h2>
          <p className="fade-up text-text-secondary text-lg">从检索到报告，全流程 AI 驱动</p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5 stagger">
          {features.map((f) => (
            <div key={f.title} className="fade-up glass-card rounded-2xl p-7">
              <div className="w-10 h-10 rounded-lg bg-accent-blue/10 border border-accent-blue/20 flex items-center justify-center text-accent-blue mb-5">
                {f.icon}
              </div>
              <h3 className="text-base font-semibold text-text-primary mb-2">{f.title}</h3>
              <p className="text-sm text-text-secondary leading-relaxed">{f.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ── Workflow ── */
function Workflow() {
  const ref = useFadeIn()
  return (
    <section id="workflow" className="relative z-10 py-28 md:py-36" ref={ref}>
      <div className="max-w-6xl mx-auto px-6">
        <div className="text-center mb-16">
          <h2 className="fade-up text-3xl md:text-4xl font-bold tracking-tight mb-4">工作流程</h2>
          <p className="fade-up text-text-secondary text-lg">7 个阶段，从输入到报告全自动</p>
        </div>

        <div className="fade-up hidden md:flex items-start justify-between relative">
          <div className="absolute top-5 left-[7%] right-[7%] h-px bg-gradient-to-r from-accent-blue/40 via-accent-violet/30 to-accent-mint/40" />
          {steps.map((s, i) => (
            <div key={s} className="flex flex-col items-center relative z-10 flex-1 group">
              <div className="w-10 h-10 rounded-full border border-accent-blue/30 bg-bg-card flex items-center justify-center text-xs font-semibold text-accent-blue mb-3 group-hover:bg-accent-blue/10 group-hover:border-accent-blue/50 group-hover:scale-110 transition-all">
                {i + 1}
              </div>
              <span className="text-xs text-text-secondary text-center group-hover:text-text-primary transition-colors">{s}</span>
            </div>
          ))}
        </div>

        <div className="fade-up md:hidden flex flex-col gap-3">
          {steps.map((s, i) => (
            <div key={s} className="flex items-center gap-4">
              <div className="w-8 h-8 rounded-full border border-accent-blue/30 bg-bg-card flex items-center justify-center text-xs font-semibold text-accent-blue shrink-0">
                {i + 1}
              </div>
              <span className="text-sm text-text-secondary">{s}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ── CTA ── */
function CTA() {
  const ref = useFadeIn()
  return (
    <section className="relative z-10 py-28 md:py-36" ref={ref}>
      <div className="max-w-3xl mx-auto px-6 text-center">
        <div className="fade-up mb-6">
          <MetaBot status="success" size={64} className="mx-auto" />
        </div>
        <h2 className="fade-up text-3xl md:text-5xl font-bold tracking-tight mb-6">准备好了？</h2>
        <p className="fade-up text-text-secondary text-lg mb-10">输入你的研究主题，让镜谱帮你做出数据驱动的决策</p>
        <div className="fade-up">
          <a
            href="/app"
            className="group inline-flex items-center px-10 py-4 rounded-xl text-lg font-semibold bg-gradient-to-r from-accent-blue to-accent-violet text-white shadow-lg shadow-accent-blue/25 hover:shadow-xl hover:shadow-accent-violet/30 hover:-translate-y-0.5 transition-all"
          >
            进入工作台
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-5 h-5 ml-2 group-hover:translate-x-1 transition-transform">
              <path d="M5 12h14M12 5l7 7-7 7" />
            </svg>
          </a>
        </div>
      </div>
    </section>
  )
}

/* ── Footer ── */
function Footer() {
  return (
    <footer className="relative z-10 border-t border-border-subtle py-10">
      <div className="max-w-6xl mx-auto px-6 flex flex-col md:flex-row items-center justify-between gap-4 text-sm text-text-muted">
        <div className="flex items-center gap-2">
          <MetaBot status="idle" size={20} />
          <span>镜谱 MetaPilot © 2026</span>
        </div>
        <span>Meta 选题可行性引擎</span>
      </div>
    </footer>
  )
}

/* ── App ── */
export default function App() {
  return (
    <>
      <div className="mesh-bg" />
      <div className="dot-grid" />
      <Nav />
      <Hero />
      <Demo />
      <Features />
      <Workflow />
      <CTA />
      <Footer />
    </>
  )
}
