import { Link } from "react-router-dom";
import { motion } from "motion/react";
import { ArrowRight, BrainCircuit, Database, GitCompare, Repeat, ShieldCheck, Sparkles, Zap } from "lucide-react";
import { Logo } from "@/components/AppShell";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const fade = { initial: { opacity: 0, y: 16 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true }, transition: { duration: 0.5 } };

const LOOP = [
  { k: "RETAIN", c: "text-emerald-300 border-emerald-500/40", t: "Verified fixes, failed attempts and incident reports are retained in Hindsight, scoped to each engineer." },
  { k: "RECALL", c: "text-cyan-300 border-cyan-500/40", t: "New incidents recall similar error signatures, root causes and resolutions through semantic, keyword, graph and temporal search." },
  { k: "REFLECT", c: "text-amber-300 border-amber-500/40", t: "Hindsight reflection synthesises recurring patterns across your incident history, citing the memories it used." },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-background text-foreground" data-testid="landing-page-root">
      <header className="sticky top-0 z-40 glass border-b border-border">
        <div className="max-w-7xl mx-auto flex items-center gap-4 px-5 h-16">
          <Logo />
          <nav className="ml-auto flex items-center gap-2">
            <Link to="/sign-in" className={buttonVariants({ variant: "ghost", size: "sm" })} data-testid="landing-login-link">Log in</Link>
            <Link to="/sign-up" className={cn(buttonVariants({ size: "sm" }), "bg-violet-600 hover:bg-violet-500")} data-testid="landing-register-link">Create account</Link>
          </nav>
        </div>
      </header>

      <section className="relative overflow-hidden grid-bg">
        <div className="absolute -top-40 -left-32 size-[520px] rounded-full bg-violet-600/20 blur-[120px]" />
        <div className="absolute top-20 right-0 size-[420px] rounded-full bg-cyan-500/10 blur-[120px]" />
        <div className="relative max-w-7xl mx-auto px-5 pt-20 pb-24 grid lg:grid-cols-[1.15fr_1fr] gap-12 items-center">
          <motion.div {...fade}>
            <p className="font-mono text-xs tracking-[0.3em] text-cyan-400">SELF-LEARNING AI INCIDENT INTELLIGENCE</p>
            <h1 className="mt-4 text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tighter leading-[1.05]">
              Every incident teaches.<br />
              <span className="bg-gradient-to-r from-violet-400 to-cyan-300 bg-clip-text text-transparent">Every resolution makes us smarter.</span>
            </h1>
            <p className="mt-6 max-w-xl text-slate-300 leading-relaxed">
              RECALLX investigates production incidents with a Groq-powered agent that remembers. Confirmed fixes, failed attempts and root causes persist in Hindsight memory — so the next on-call engineer starts where the last one finished.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/sign-up" className={cn(buttonVariants({ size: "lg" }), "bg-violet-600 hover:bg-violet-500")} data-testid="hero-get-started-btn">
                Start investigating <ArrowRight className="size-4" />
              </Link>
              <Link to="/sign-in" className={buttonVariants({ size: "lg", variant: "outline" })} data-testid="hero-demo-btn">
                <Sparkles className="size-4" /> Sign in &amp; run the guided demo
              </Link>
            </div>
          </motion.div>
          <motion.div {...fade} transition={{ duration: 0.6, delay: 0.1 }} className="rounded-xl border border-border bg-card/80 p-5 shadow-2xl backdrop-blur">
            <div className="flex items-center gap-2 font-mono text-[11px] text-muted-foreground mb-4">
              <span className="size-2 rounded-full bg-cyan-400 animate-pulse-ring" /> INC-1002 · payments-worker · high
            </div>
            <pre className="font-mono text-[11px] leading-relaxed text-slate-300 bg-[#050810] rounded-md p-3 overflow-x-auto">{`ERROR QueuePool limit of size 10 overflow 5
      reached, connection timed out, timeout 30.00
WARN  pgbouncer cl_waiting=340 sv_active=20`}</pre>
            <div className="mt-4 rounded-md border border-cyan-500/30 bg-cyan-500/5 p-3">
              <p className="font-mono text-[10px] tracking-[0.2em] text-cyan-300">RECALLED FROM HINDSIGHT</p>
              <p className="text-sm mt-1 text-slate-200">INC-1001: same signature on checkout-api — verified fix raised the pgbouncer pool and right-sized per-pod pools.</p>
            </div>
            <div className="mt-3 rounded-md border border-violet-500/30 bg-violet-500/5 p-3">
              <p className="font-mono text-[10px] tracking-[0.2em] text-violet-300">MEMORY-INFORMED RECOMMENDATION</p>
              <p className="text-sm mt-1 text-slate-200">Check pgbouncer cl_waiting first; the scale-out mirrors the earlier verified failure.</p>
            </div>
            <p className="mt-3 text-[10px] font-mono text-muted-foreground">Illustration of the workflow — sign in to run it live.</p>
          </motion.div>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 py-20">
        <motion.h2 {...fade} className="text-3xl font-semibold tracking-tight">The learning loop</motion.h2>
        <div className="mt-8 grid md:grid-cols-3 gap-4">
          {LOOP.map((l, i) => (
            <motion.div key={l.k} {...fade} transition={{ delay: i * 0.08, duration: 0.5 }} className={cn("rounded-lg border bg-card/70 p-5", l.c)}>
              <p className="font-mono text-xs tracking-[0.3em]">{l.k}</p>
              <p className="mt-3 text-sm text-slate-300 leading-relaxed">{l.t}</p>
            </motion.div>
          ))}
        </div>
      </section>

      <section className="border-y border-border bg-sidebar/60">
        <div className="max-w-7xl mx-auto px-5 py-16 grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {[
            { i: GitCompare, t: "Before vs after memory", d: "Run the same incident with and without Hindsight to see what memory changes." },
            { i: ShieldCheck, t: "Evidence, not guesses", d: "Log excerpts are checked against your data; root causes stay hypotheses until verified." },
            { i: Repeat, t: "Learns from failures", d: "Failed fixes are remembered so the agent stops recommending them." },
            { i: Zap, t: "Groq tool-calling agent", d: "The agent searches memory and incident history itself before answering." },
          ].map((f) => (
            <div key={f.t}>
              <f.i className="size-5 text-cyan-400" />
              <p className="mt-3 font-heading font-semibold">{f.t}</p>
              <p className="mt-1 text-sm text-muted-foreground">{f.d}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 py-20 grid lg:grid-cols-2 gap-10 items-center">
        <div>
          <h2 className="text-3xl font-semibold tracking-tight">Architecture</h2>
          <p className="mt-3 text-slate-300">React + TypeScript frontend, FastAPI backend, PostgreSQL system of record, Groq for reasoning and Hindsight Cloud as the persistent memory layer. Secrets stay server-side.</p>
        </div>
        <div className="grid grid-cols-2 gap-3 font-mono text-xs">
          {[{ i: Database, t: "PostgreSQL", d: "incidents · investigations · outcomes" }, { i: BrainCircuit, t: "Hindsight Cloud", d: "retain · recall · reflect" }, { i: Zap, t: "Groq", d: "gpt-oss-120b · tools · JSON schema" }, { i: ShieldCheck, t: "Auth", d: "per-engineer isolation" }].map((b) => (
            <div key={b.t} className="rounded-lg border border-border bg-card/70 p-4">
              <b.i className="size-4 text-violet-300" />
              <p className="mt-2 text-slate-100">{b.t}</p>
              <p className="text-muted-foreground">{b.d}</p>
            </div>
          ))}
        </div>
      </section>
      <footer className="border-t border-border py-8 text-center text-xs text-muted-foreground font-mono">RECALLX · Every Incident Teaches. Every Resolution Makes Us Smarter.</footer>
    </div>
  );
}
