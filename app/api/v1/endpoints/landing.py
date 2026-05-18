"""
Landing page for the Universal Practice Management Platform API.
Served at GET / — shows an animated 3D workflow overview.
"""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

_HTML_PART1 = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Practice Manager — Universal Practice Management Platform</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
:root{
  --blue:#4F8EF7;--purple:#7C3AED;--green:#10B981;--orange:#F59E0B;
  --dark:#0A0E1A;--card:#111827;--border:#1F2937;--text:#F9FAFB;--muted:#9CA3AF;
}
body{background:var(--dark);color:var(--text);font-family:'Inter',system-ui,sans-serif;overflow-x:hidden}
canvas#bg{position:fixed;top:0;left:0;width:100%;height:100%;z-index:0;opacity:.35}
.wrap{position:relative;z-index:1}

/* NAV */
nav{display:flex;align-items:center;justify-content:space-between;padding:1.25rem 2rem;border-bottom:1px solid var(--border);backdrop-filter:blur(12px);background:rgba(10,14,26,.7);position:sticky;top:0;z-index:100}
.logo{display:flex;align-items:center;gap:.75rem;font-weight:800;font-size:1.1rem;letter-spacing:-.02em}
.logo-icon{width:36px;height:36px;background:linear-gradient(135deg,var(--blue),var(--purple));border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:1.1rem}
.nav-links{display:flex;gap:1.5rem;align-items:center}
.nav-links a{color:var(--muted);text-decoration:none;font-size:.875rem;transition:color .2s}
.nav-links a:hover{color:var(--text)}
.btn{padding:.5rem 1.25rem;border-radius:8px;font-size:.875rem;font-weight:600;cursor:pointer;transition:all .2s;text-decoration:none;display:inline-flex;align-items:center;gap:.5rem}
.btn-primary{background:linear-gradient(135deg,var(--blue),var(--purple));color:#fff;border:none}
.btn-primary:hover{opacity:.9;transform:translateY(-1px)}
.btn-outline{background:transparent;color:var(--text);border:1px solid var(--border)}
.btn-outline:hover{border-color:var(--blue);color:var(--blue)}

/* HERO */
.hero{text-align:center;padding:6rem 2rem 4rem;max-width:900px;margin:0 auto}
.badge{display:inline-flex;align-items:center;gap:.5rem;background:rgba(79,142,247,.1);border:1px solid rgba(79,142,247,.3);color:var(--blue);padding:.35rem 1rem;border-radius:999px;font-size:.8rem;font-weight:600;margin-bottom:1.5rem;animation:fadeUp .6s ease both}
.hero h1{font-size:clamp(2.5rem,6vw,4.5rem);font-weight:900;line-height:1.05;letter-spacing:-.04em;margin-bottom:1.5rem;animation:fadeUp .6s .1s ease both}
.hero h1 span{background:linear-gradient(135deg,var(--blue),var(--purple));-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.hero p{font-size:1.15rem;color:var(--muted);max-width:600px;margin:0 auto 2.5rem;line-height:1.7;animation:fadeUp .6s .2s ease both}
.hero-btns{display:flex;gap:1rem;justify-content:center;flex-wrap:wrap;animation:fadeUp .6s .3s ease both}
.stats-row{display:flex;gap:2rem;justify-content:center;flex-wrap:wrap;margin-top:3rem;animation:fadeUp .6s .4s ease both}
.stat{text-align:center}
.stat-num{font-size:2rem;font-weight:800;background:linear-gradient(135deg,var(--blue),var(--purple));-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.stat-label{font-size:.8rem;color:var(--muted);margin-top:.25rem}

/* WORKFLOW */
.section{padding:5rem 2rem;max-width:1200px;margin:0 auto}
.section-label{font-size:.75rem;font-weight:700;letter-spacing:.15em;text-transform:uppercase;color:var(--blue);margin-bottom:.75rem}
.section-title{font-size:clamp(1.75rem,4vw,2.75rem);font-weight:800;letter-spacing:-.03em;margin-bottom:1rem}
.section-sub{color:var(--muted);font-size:1rem;line-height:1.7;max-width:600px;margin-bottom:3rem}

/* WORKFLOW STEPS */
.workflow{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1.5rem;position:relative}
.workflow::before{content:'';position:absolute;top:3rem;left:10%;right:10%;height:2px;background:linear-gradient(90deg,var(--blue),var(--purple),var(--green));opacity:.3;z-index:0}
.step{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:1.75rem;position:relative;z-index:1;transition:all .3s;animation:fadeUp .6s ease both}
.step:hover{border-color:var(--blue);transform:translateY(-4px);box-shadow:0 20px 40px rgba(79,142,247,.15)}
.step-num{width:40px;height:40px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:.9rem;margin-bottom:1rem}
.step h3{font-size:1rem;font-weight:700;margin-bottom:.5rem}
.step p{font-size:.85rem;color:var(--muted);line-height:1.6}
.step-arrow{position:absolute;right:-1rem;top:50%;transform:translateY(-50%);color:var(--blue);font-size:1.25rem;z-index:2}

/* INDUSTRIES */
.industries{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1rem}
.industry-card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:1.25rem;text-align:center;transition:all .3s;cursor:pointer}
.industry-card:hover{border-color:var(--purple);transform:translateY(-3px)}
.industry-icon{font-size:2rem;margin-bottom:.75rem}
.industry-card h4{font-size:.875rem;font-weight:700;margin-bottom:.25rem}
.industry-card p{font-size:.75rem;color:var(--muted)}

/* TECH STACK */
.tech-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:1.5rem}
.tech-card{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:1.75rem}
.tech-card h3{font-size:1rem;font-weight:700;margin-bottom:1rem;display:flex;align-items:center;gap:.5rem}
.tech-tags{display:flex;flex-wrap:wrap;gap:.5rem}
.tag{background:rgba(79,142,247,.1);border:1px solid rgba(79,142,247,.2);color:var(--blue);padding:.25rem .75rem;border-radius:999px;font-size:.75rem;font-weight:600}
.tag.green{background:rgba(16,185,129,.1);border-color:rgba(16,185,129,.2);color:var(--green)}
.tag.purple{background:rgba(124,58,237,.1);border-color:rgba(124,58,237,.2);color:#A78BFA}
.tag.orange{background:rgba(245,158,11,.1);border-color:rgba(245,158,11,.2);color:var(--orange)}

/* API FLOW */
.api-flow{display:grid;grid-template-columns:1fr auto 1fr auto 1fr;gap:1rem;align-items:center}
.api-box{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:1.25rem;text-align:center}
.api-box h4{font-size:.875rem;font-weight:700;margin-bottom:.5rem}
.api-box p{font-size:.75rem;color:var(--muted)}
.api-arrow{color:var(--blue);font-size:1.5rem;text-align:center}

/* FOOTER */
footer{border-top:1px solid var(--border);padding:2rem;text-align:center;color:var(--muted);font-size:.85rem}
footer a{color:var(--blue);text-decoration:none}

/* ANIMATIONS */
@keyframes fadeUp{from{opacity:0;transform:translateY(24px)}to{opacity:1;transform:translateY(0)}}
@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
.float{animation:float 4s ease-in-out infinite}

/* RESPONSIVE */
@media(max-width:768px){
  .api-flow{grid-template-columns:1fr;gap:.75rem}
  .api-arrow{transform:rotate(90deg)}
  .workflow::before{display:none}
  .step-arrow{display:none}
  nav .nav-links{display:none}
}
</style>
</head>
<body>
<canvas id="bg"></canvas>
<div class="wrap">
"""

_HTML_PART2 = """
<!-- NAV -->
<nav>
  <div class="logo">
    <div class="logo-icon">📊</div>
    Practice Manager
  </div>
  <div class="nav-links">
    <a href="#workflow">Workflow</a>
    <a href="#industries">Industries</a>
    <a href="#stack">Tech Stack</a>
    <a href="/docs" target="_blank">API Docs</a>
  </div>
  <div style="display:flex;gap:.75rem">
    <a href="/docs" class="btn btn-outline">Swagger UI</a>
    <a href="http://localhost:3000" class="btn btn-primary">🚀 Open App</a>
  </div>
</nav>

<!-- HERO -->
<div class="hero">
  <div class="badge">🏆 Universal Practice Management Platform</div>
  <h1>One Platform.<br/><span>7 Industries.</span><br/>200+ APIs.</h1>
  <p>A production-ready multi-tenant SaaS for CA firms, Law firms, CS firms, IT companies, HR agencies, Marketing studios, and Consulting groups — all from a single codebase.</p>
  <div class="hero-btns">
    <a href="/docs" class="btn btn-primary">📖 Explore API Docs</a>
    <a href="http://localhost:3000" class="btn btn-outline">🖥️ Open Web App</a>
    <a href="/redoc" class="btn btn-outline">📋 ReDoc</a>
  </div>
  <div class="stats-row">
    <div class="stat"><div class="stat-num">200+</div><div class="stat-label">API Routes</div></div>
    <div class="stat"><div class="stat-num">26</div><div class="stat-label">Modules</div></div>
    <div class="stat"><div class="stat-num">7</div><div class="stat-label">Industry Verticals</div></div>
    <div class="stat"><div class="stat-num">60+</div><div class="stat-label">DB Models</div></div>
    <div class="stat"><div class="stat-num">3</div><div class="stat-label">Apps (Web+Mobile+Portal)</div></div>
  </div>
</div>

<!-- WORKFLOW SECTION -->
<div class="section" id="workflow">
  <div class="section-label">How It Works</div>
  <div class="section-title">End-to-End Workflow</div>
  <div class="section-sub">From client onboarding to invoice collection — every step is automated, tracked, and auditable.</div>
  <div class="workflow">
    <div class="step" style="animation-delay:.0s;--c:#4F8EF7">
      <div class="step-num" style="background:rgba(79,142,247,.15);color:#4F8EF7">01</div>
      <h3>🏢 Tenant Onboarding</h3>
      <p>Register your firm, choose your industry vertical, configure white-label branding and custom domain.</p>
      <div class="step-arrow">→</div>
    </div>
    <div class="step" style="animation-delay:.1s">
      <div class="step-num" style="background:rgba(124,58,237,.15);color:#A78BFA">02</div>
      <h3>👥 Client Management</h3>
      <p>Add clients with contacts, PAN, GSTIN, service packages. Enable portal access for self-service.</p>
      <div class="step-arrow">→</div>
    </div>
    <div class="step" style="animation-delay:.2s">
      <div class="step-num" style="background:rgba(16,185,129,.15);color:#10B981">03</div>
      <h3>✅ Task & Compliance</h3>
      <p>Create tasks with checklists, assign to team, track deadlines. Auto-generate compliance tasks from calendar.</p>
      <div class="step-arrow">→</div>
    </div>
    <div class="step" style="animation-delay:.3s">
      <div class="step-num" style="background:rgba(245,158,11,.15);color:#F59E0B">04</div>
      <h3>⏱️ Time & Attendance</h3>
      <p>Live timer, manual entries, WFH/office toggle, leave management with approval workflow.</p>
      <div class="step-arrow">→</div>
    </div>
    <div class="step" style="animation-delay:.4s">
      <div class="step-num" style="background:rgba(239,68,68,.15);color:#F87171">05</div>
      <h3>💰 Billing & Invoicing</h3>
      <p>Generate invoices, collect payments via Razorpay, export to Tally. Auto-reminders for overdue invoices.</p>
    </div>
  </div>
</div>

<!-- API FLOW -->
<div class="section">
  <div class="section-label">Architecture</div>
  <div class="section-title">Request Flow</div>
  <div class="section-sub">Every API request goes through tenant resolution, JWT auth, role checks, and audit logging.</div>
  <div class="api-flow">
    <div class="api-box">
      <h4>🌐 Client</h4>
      <p>Web App · Mobile · Portal</p>
      <div style="margin-top:.75rem;font-size:.75rem;color:#4F8EF7">Bearer Token<br/>X-Tenant-ID</div>
    </div>
    <div class="api-arrow">→</div>
    <div class="api-box">
      <h4>🛡️ Middleware</h4>
      <p>Tenant Resolution<br/>JWT Auth<br/>Rate Limiting<br/>Audit Log</p>
    </div>
    <div class="api-arrow">→</div>
    <div class="api-box">
      <h4>⚡ FastAPI</h4>
      <p>26 Modules<br/>200+ Routes<br/>Role Guards<br/>Pydantic v2</p>
    </div>
  </div>
  <div class="api-flow" style="margin-top:1rem">
    <div class="api-box">
      <h4>🗄️ PostgreSQL</h4>
      <p>60+ Tables<br/>Async SQLAlchemy<br/>Soft Delete<br/>Multi-tenant</p>
    </div>
    <div class="api-arrow">↔</div>
    <div class="api-box">
      <h4>⚡ Redis</h4>
      <p>Session Cache<br/>Rate Limiting<br/>Pub/Sub Chat<br/>Celery Broker</p>
    </div>
    <div class="api-arrow">↔</div>
    <div class="api-box">
      <h4>🔄 Celery</h4>
      <p>14 Scheduled Jobs<br/>Payment Reminders<br/>SLA Alerts<br/>FCM Push</p>
    </div>
  </div>
</div>

<!-- INDUSTRIES -->
<div class="section" id="industries">
  <div class="section-label">Industry Verticals</div>
  <div class="section-title">Built for 7 Professions</div>
  <div class="section-sub">Each industry gets its own feature set, terminology, and workflow — all from the same platform.</div>
  <div class="industries">
    <div class="industry-card">
      <div class="industry-icon">📊</div>
      <h4>CA Firm</h4>
      <p>DSC · ITR · Form 26AS · GST · Tally</p>
    </div>
    <div class="industry-card">
      <div class="industry-icon">⚖️</div>
      <h4>Law Firm</h4>
      <p>Cases · Hearings · Counsel · Retainers</p>
    </div>
    <div class="industry-card">
      <div class="industry-icon">📋</div>
      <h4>CS Firm</h4>
      <p>Board Meetings · Share Registry · ROC · MCA</p>
    </div>
    <div class="industry-card">
      <div class="industry-icon">💻</div>
      <h4>IT Company</h4>
      <p>Sprints · Bugs · SLA · GitHub</p>
    </div>
    <div class="industry-card">
      <div class="industry-icon">👥</div>
      <h4>HR Firm</h4>
      <p>Jobs · Candidates · Interviews · Placement</p>
    </div>
    <div class="industry-card">
      <div class="industry-icon">📣</div>
      <h4>Marketing</h4>
      <p>Campaigns · Content · Media Plans · Brand</p>
    </div>
    <div class="industry-card">
      <div class="industry-icon">🎯</div>
      <h4>Consulting</h4>
      <p>Milestones · Deliverables · Engagement Letters</p>
    </div>
  </div>
</div>

<!-- TECH STACK -->
<div class="section" id="stack">
  <div class="section-label">Technology</div>
  <div class="section-title">Production-Grade Stack</div>
  <div class="tech-grid">
    <div class="tech-card">
      <h3>⚡ Backend</h3>
      <div class="tech-tags">
        <span class="tag">FastAPI 0.115</span>
        <span class="tag">Python 3.11</span>
        <span class="tag">SQLAlchemy 2.0</span>
        <span class="tag">Pydantic v2</span>
        <span class="tag">Alembic</span>
        <span class="tag">Celery 5</span>
      </div>
    </div>
    <div class="tech-card">
      <h3>🗄️ Data</h3>
      <div class="tech-tags">
        <span class="tag green">PostgreSQL 17</span>
        <span class="tag green">Redis 7</span>
        <span class="tag green">asyncpg</span>
        <span class="tag green">AES-256</span>
      </div>
    </div>
    <div class="tech-card">
      <h3>🖥️ Frontend</h3>
      <div class="tech-tags">
        <span class="tag purple">React 19</span>
        <span class="tag purple">TypeScript</span>
        <span class="tag purple">Vite</span>
        <span class="tag purple">Tailwind v4</span>
        <span class="tag purple">TanStack Query</span>
      </div>
    </div>
    <div class="tech-card">
      <h3>📱 Mobile</h3>
      <div class="tech-tags">
        <span class="tag orange">Expo RN 54</span>
        <span class="tag orange">Team App</span>
        <span class="tag orange">Client Portal</span>
        <span class="tag orange">Biometric Auth</span>
      </div>
    </div>
    <div class="tech-card">
      <h3>💳 Payments</h3>
      <div class="tech-tags">
        <span class="tag">Razorpay</span>
        <span class="tag">PayU</span>
        <span class="tag">PhonePe</span>
        <span class="tag">HMAC-SHA256</span>
      </div>
    </div>
    <div class="tech-card">
      <h3>🔌 Integrations</h3>
      <div class="tech-tags">
        <span class="tag green">GST Portal</span>
        <span class="tag green">MCA V3</span>
        <span class="tag green">Tally ERP</span>
        <span class="tag green">GitHub</span>
        <span class="tag green">Slack</span>
        <span class="tag green">WhatsApp</span>
      </div>
    </div>
  </div>
</div>

<!-- QUICK START -->
<div class="section">
  <div class="section-label">Quick Start</div>
  <div class="section-title">Try the API in 30 seconds</div>
  <div style="background:var(--card);border:1px solid var(--border);border-radius:16px;padding:2rem;font-family:monospace;font-size:.875rem;line-height:1.8">
    <div style="color:#9CA3AF;margin-bottom:1rem"># 1. Login and get your token</div>
    <div style="color:#4F8EF7">POST</div> <span style="color:#F9FAFB">/api/v1/auth/login</span>
    <div style="color:#6B7280;margin-left:1rem">{"email": "admin@sharma-ca.com", "password": "Password@123",</div>
    <div style="color:#6B7280;margin-left:1rem"> "tenant_id": "37eb7e83-d414-4c86-96c4-191a68da42f1"}</div>
    <br/>
    <div style="color:#9CA3AF"># 2. Use the token in Swagger UI → Authorize button</div>
    <div style="color:#9CA3AF"># 3. Set X-Tenant-ID header to your tenant UUID</div>
    <br/>
    <div style="color:#10B981">✓ Platform Super Admin: superadmin@platform.com / SuperAdmin@123</div>
    <div style="color:#10B981">✓ Tenant ID: a0000000-0000-0000-0000-000000000001</div>
  </div>
  <div style="display:flex;gap:1rem;margin-top:1.5rem;flex-wrap:wrap">
    <a href="/docs" class="btn btn-primary">📖 Open Swagger UI</a>
    <a href="/redoc" class="btn btn-outline">📋 Open ReDoc</a>
    <a href="http://localhost:3000" class="btn btn-outline">🖥️ Open Web App</a>
    <a href="http://localhost:3000/portal/login" class="btn btn-outline">🌐 Client Portal</a>
  </div>
</div>

<footer>
  <p>Universal Practice Management Platform &nbsp;·&nbsp; FastAPI + React + React Native &nbsp;·&nbsp;
  <a href="/docs">API Docs</a> &nbsp;·&nbsp; <a href="/health">Health Check</a></p>
  <p style="margin-top:.5rem;font-size:.75rem">Multi-tenant SaaS · 7 Industries · 200+ Routes · Production Ready</p>
</footer>
</div>

<script>
// Animated particle background
const canvas = document.getElementById('bg');
const ctx = canvas.getContext('2d');
let W, H, particles = [];

function resize() {
  W = canvas.width = window.innerWidth;
  H = canvas.height = window.innerHeight;
}
resize();
window.addEventListener('resize', resize);

class Particle {
  constructor() { this.reset(); }
  reset() {
    this.x = Math.random() * W;
    this.y = Math.random() * H;
    this.vx = (Math.random() - .5) * .4;
    this.vy = (Math.random() - .5) * .4;
    this.r = Math.random() * 2 + .5;
    this.alpha = Math.random() * .6 + .2;
    this.color = ['#4F8EF7','#7C3AED','#10B981','#F59E0B'][Math.floor(Math.random()*4)];
  }
  update() {
    this.x += this.vx; this.y += this.vy;
    if (this.x < 0 || this.x > W || this.y < 0 || this.y > H) this.reset();
  }
  draw() {
    ctx.beginPath();
    ctx.arc(this.x, this.y, this.r, 0, Math.PI * 2);
    ctx.fillStyle = this.color;
    ctx.globalAlpha = this.alpha;
    ctx.fill();
  }
}

for (let i = 0; i < 120; i++) particles.push(new Particle());

function drawConnections() {
  for (let i = 0; i < particles.length; i++) {
    for (let j = i + 1; j < particles.length; j++) {
      const dx = particles[i].x - particles[j].x;
      const dy = particles[i].y - particles[j].y;
      const dist = Math.sqrt(dx*dx + dy*dy);
      if (dist < 100) {
        ctx.beginPath();
        ctx.moveTo(particles[i].x, particles[i].y);
        ctx.lineTo(particles[j].x, particles[j].y);
        ctx.strokeStyle = '#4F8EF7';
        ctx.globalAlpha = (1 - dist/100) * .15;
        ctx.lineWidth = .5;
        ctx.stroke();
      }
    }
  }
}

function animate() {
  ctx.clearRect(0, 0, W, H);
  particles.forEach(p => { p.update(); p.draw(); });
  drawConnections();
  ctx.globalAlpha = 1;
  requestAnimationFrame(animate);
}
animate();

// Scroll animations
const observer = new IntersectionObserver((entries) => {
  entries.forEach(e => {
    if (e.isIntersecting) {
      e.target.style.opacity = '1';
      e.target.style.transform = 'translateY(0)';
    }
  });
}, { threshold: .1 });

document.querySelectorAll('.step,.industry-card,.tech-card,.api-box').forEach(el => {
  el.style.opacity = '0';
  el.style.transform = 'translateY(20px)';
  el.style.transition = 'opacity .5s ease, transform .5s ease';
  observer.observe(el);
});
</script>
</body></html>
"""

LANDING_HTML = _HTML_PART1 + _HTML_PART2


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def landing():
    """Animated landing page showing platform workflow and architecture."""
    return HTMLResponse(content=LANDING_HTML)
