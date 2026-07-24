import { useState, useEffect, useRef } from "react";

const FEATURES = [
  {
    icon: "🧠",
    title: "Multi-Agent AI",
    desc: "A Triage Agent (Groq) intelligently routes your requests to a Booking Specialist (Gemini) — two specialized AI agents working in perfect sync.",
  },
  {
    icon: "🗓️",
    title: "Smart Scheduling",
    desc: "Book, check, cancel, or reschedule appointments using natural language. Just say \"Book tomorrow at 3pm\" and it's done.",
  },
  {
    icon: "🔄",
    title: "Auto Fallback",
    desc: "If Gemini hits a rate limit, the system seamlessly falls back to Groq's Llama-3.3-70B — zero disruption to your experience.",
  },
  {
    icon: "🔐",
    title: "Secure Auth",
    desc: "PBKDF2-HMAC-SHA256 password hashing with Bearer token sessions. Your data stays yours.",
  },
  {
    icon: "💬",
    title: "Chat History",
    desc: "All conversations are persisted. Browse, resume, or delete threads from the sidebar — nothing is lost on refresh.",
  },
  {
    icon: "🔔",
    title: "Webhook Alerts",
    desc: "Receive booking confirmations via webhook. Connect your Webhook.site or Pipedream URL for real-time notifications.",
  },
];

const STEPS = [
  { num: "01", title: "Create Account", desc: "Register with your email and a secure password. Takes 10 seconds." },
  { num: "02", title: "Start a Conversation", desc: "Type naturally — \"Book a meeting tomorrow at 2pm\" or \"What's free today?\"" },
  { num: "03", title: "AI Handles the Rest", desc: "Triage Agent routes, Booking Specialist checks availability and books your slot." },
  { num: "04", title: "Get Confirmed", desc: "Receive instant confirmation in chat, plus optional webhook or email notifications." },
];

const TECH = [
  "FastAPI", "LangGraph", "Groq", "Gemini", "React", "Vite", "SQLite", "Python 3.12",
];

const TOOLS = [
  { icon: "🔍", name: "check_availability", desc: "Check which time slots are free on any date" },
  { icon: "📌", name: "reserve_slot", desc: "Book a specific date and time slot" },
  { icon: "📋", name: "list_bookings", desc: "View all your upcoming appointments" },
  { icon: "🗑️", name: "cancel_slot", desc: "Cancel an existing booking" },
  { icon: "🔄", name: "reschedule_slot", desc: "Move a booking to a new date/time" },
  { icon: "📨", name: "send_booking_notification", desc: "Send confirmations via webhook or email" },
];

export default function LandingPage({ onGetStarted, onSignIn }) {
  const [scrolled, setScrolled] = useState(false);
  const [activeFeature, setActiveFeature] = useState(0);
  const featureInterval = useRef(null);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 40);
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    featureInterval.current = setInterval(() => {
      setActiveFeature((prev) => (prev + 1) % FEATURES.length);
    }, 3000);
    return () => clearInterval(featureInterval.current);
  }, []);

  const scrollTo = (id) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="landing">
      {/* Nav */}
      <nav className={`landing-nav ${scrolled ? "landing-nav--scrolled" : ""}`}>
        <div className="landing-nav-inner">
          <div className="landing-logo" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>
            <span className="landing-logo-icon">📅</span>
            <span className="landing-logo-text">Scheduling Assistant</span>
          </div>
          <div className="landing-nav-links">
            <button className="landing-nav-link" onClick={() => scrollTo("features")}>Features</button>
            <button className="landing-nav-link" onClick={() => scrollTo("how-it-works")}>How It Works</button>
            
            <div className="landing-nav-actions">
              <button className="landing-btn landing-btn--ghost" onClick={onSignIn}>Sign In</button>
              <button className="landing-btn landing-btn--primary" onClick={onGetStarted}>Get Started</button>
            </div>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="landing-hero">
        <div className="landing-hero-bg">
          <div className="landing-hero-orb landing-hero-orb--1" />
          <div className="landing-hero-orb landing-hero-orb--2" />
          <div className="landing-hero-orb landing-hero-orb--3" />
        </div>
        <div className="landing-hero-inner">
          <div className="landing-hero-badge">
            <span className="landing-hero-badge-dot" />
            Powered by LangGraph + Groq + Gemini
          </div>
          <h1 className="landing-hero-title">
            Your AI-Powered
            <br />
            <span className="landing-hero-gradient">Scheduling Assistant</span>
          </h1>
          <p className="landing-hero-subtitle">
            Book, check, cancel, and reschedule appointments through natural conversation.
            Two specialized AI agents work together to handle your calendar — just type what you need.
          </p>
          <div className="landing-hero-actions">
            <button className="landing-btn landing-btn--primary landing-btn--large" onClick={onGetStarted}>
              Get Started Free
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>
            </button>
            <button className="landing-btn landing-btn--ghost landing-btn--large" onClick={() => scrollTo("features")}>
              Learn More
            </button>
          </div>
          <div className="landing-hero-stats">
            <div className="landing-hero-stat">
              <span className="landing-hero-stat-value">2</span>
              <span className="landing-hero-stat-label">AI Agents</span>
            </div>
            <div className="landing-hero-stat">
              <span className="landing-hero-stat-value">6</span>
              <span className="landing-hero-stat-label">Booking Tools</span>
            </div>
            <div className="landing-hero-stat">
              <span className="landing-hero-stat-value">100%</span>
              <span className="landing-hero-stat-label">Natural Language</span>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="landing-section">
        <div className="landing-section-header">
          <span className="landing-section-tag">Features</span>
          <h2 className="landing-section-title">Everything You Need to Manage Appointments</h2>
          <p className="landing-section-desc">
            Two specialized AI agents, six powerful tools — all accessible through natural conversation.
          </p>
        </div>

        {/* Rotating feature highlight */}
        <div className="landing-feature-spotlight">
          <div className="landing-feature-spotlight-inner">
            {FEATURES.map((f, i) => (
              <div key={f.title} className={`landing-feature-spotlight-card ${i === activeFeature ? "active" : ""}`}>
                <span className="landing-feature-spotlight-icon">{f.icon}</span>
                <h3>{f.title}</h3>
                <p>{f.desc}</p>
              </div>
            ))}
          </div>
          <div className="landing-feature-dots">
            {FEATURES.map((_, i) => (
              <button key={i} className={`landing-feature-dot ${i === activeFeature ? "active" : ""}`} onClick={() => setActiveFeature(i)} />
            ))}
          </div>
        </div>

        {/* Tools grid */}
        <div className="landing-tools-grid">
          <h3 className="landing-tools-grid-title">Six Booking Tools at Your Command</h3>
          <div className="landing-tools-cards">
            {TOOLS.map((tool) => (
              <div key={tool.name} className="landing-tool-card">
                <div className="landing-tool-card-header">
                  <span className="landing-tool-card-icon">{tool.icon}</span>
                  <code className="landing-tool-card-name">{tool.name}</code>
                </div>
                <p className="landing-tool-card-desc">{tool.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="landing-section landing-section--alt">
        <div className="landing-section-header">
          <span className="landing-section-tag">How It Works</span>
          <h2 className="landing-section-title">From Message to Booking in Seconds</h2>
          <p className="landing-section-desc">
            The entire flow is handled by a LangGraph state machine — no forms, no calendars, just text.
          </p>
        </div>
        <div className="landing-steps">
          {STEPS.map((step) => (
            <div key={step.num} className="landing-step">
              <div className="landing-step-num">{step.num}</div>
              <div className="landing-step-content">
                <h3 className="landing-step-title">{step.title}</h3>
                <p className="landing-step-desc">{step.desc}</p>
              </div>
              {step.num !== "04" && <div className="landing-step-connector" />}
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="landing-section">
        <div className="landing-cta">
          <h2 className="landing-cta-title">Ready to Simplify Your Scheduling?</h2>
          <p className="landing-cta-desc">Create an account and start booking appointments with natural language — no training needed.</p>
          <button className="landing-btn landing-btn--primary landing-btn--large" onClick={onGetStarted}>
            Get Started Free
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>
          </button>
        </div>
      </section>

      {/* Footer */}
      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <div className="landing-footer-brand">
            <span className="landing-footer-logo">📅 Scheduling Assistant</span>
            <p className="landing-footer-desc">Multi-Agent AI scheduling powered by LangGraph, Groq, and Gemini.</p>
          </div>
          <div className="landing-footer-links">
            <button className="landing-footer-link" onClick={() => scrollTo("features")}>Features</button>
            <button className="landing-footer-link" onClick={() => scrollTo("how-it-works")}>How It Works</button>
            <button className="landing-footer-link" onClick={() => scrollTo("cta")}>Get Started</button>
            <button className="landing-footer-link" onClick={onSignIn}>Sign In</button>
          </div>
        </div>
        <div className="landing-footer-bottom">
          <span>Built with FastAPI, LangGraph, React &middot; Deployed on Render + Vercel</span>
        </div>
      </footer>
    </div>
  );
}