import Station from "./Station";
import "./home.css";

const projects = [
  {
    number: "01",
    name: "MB4X Radio Archive",
    type: "Contest log & audio",
    description:
      "Find a contact from the 2026 IARU HF Championship and hear it as it happened at MB4X. Listen to either radio or both together.",
    note: "4,606 QSOs · 24 hours of audio",
    href: "/projects/mb4x-radio-archive/",
    linkText: "Explore the archive",
  },
  {
    number: "02",
    name: "WRTC 2030 Analysis",
    type: "Standings & simulation",
    description:
      "See where you stand in your qualification area, follow the youth race, and try out different scores for upcoming contests.",
    note: "3830 claims · Sponsor results",
    href: "/projects/wrtc2030/",
    linkText: "Open analyzer",
  },
];

export default function HomePage() {
  return (
    <div className="n4-home">
      <a className="n4-skip" href="#content">Skip to content</a>

      <header className="n4-header">
        <div className="n4-container n4-header-inner">
          <a className="n4-brand" href="/" aria-label="Max Freedman, N4ML — home">
            <svg width="36" height="36" viewBox="0 0 36 36" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M12 31l6-17 6 17m-10-4h8M12 18a8 8 0 0 1 0-11m12 11a8 8 0 0 0 0-11M8 22A14 14 0 0 1 8 3m20 19a14 14 0 0 0 0-19"/>
              <circle cx="18" cy="13" r="2" fill="currentColor"/>
            </svg>
            <strong>N4ML</strong>
            <span>Max Freedman</span>
          </a>
          <nav className="n4-nav" aria-label="Main navigation">
            <a href="#projects">Projects</a>
            <a href="#about">About</a>
            <a href="#elsewhere">Elsewhere</a>
          </nav>
        </div>
      </header>

      <main id="content" tabIndex={-1}>
        <section className="n4-hero n4-container" aria-labelledby="intro-title">
          <div className="n4-hero-copy">
            <p className="n4-overline">Amateur radio operator · N4ML</p>
            <h1 id="intro-title">Hi, I&apos;m <em>Max.</em></h1>
            <p className="n4-lede">
              I chase distant signals, compete in radio contests, and build tools for the people I meet on the air.
            </p>
            <a className="n4-text-link" href="#projects">Explore my projects <span aria-hidden="true">↓</span></a>
          </div>
          <Station />
        </section>

        <section className="n4-projects n4-container" id="projects" aria-labelledby="projects-title">
          <div className="n4-section-heading">
            <h2 id="projects-title">Radio projects</h2>
            <span aria-hidden="true">− · &nbsp; · · · · − &nbsp; − − &nbsp; · − · ·</span>
          </div>
          <div className="n4-project-list">
            {projects.map((project) => (
              <article className="n4-project" key={project.number}>
                <span className="n4-project-number" aria-hidden="true">{project.number}</span>
                <div className="n4-project-body">
                  <p className="n4-project-type">{project.type}</p>
                  <h3>{project.name}</h3>
                  <p>{project.description}</p>
                  <span className="n4-project-note">{project.note}</span>
                </div>
                <a className="n4-project-link" href={project.href} aria-label={`${project.linkText}: ${project.name}`}>
                  {project.linkText} <span aria-hidden="true">↗</span>
                </a>
              </article>
            ))}
          </div>
        </section>

        <section className="n4-about" id="about" aria-labelledby="about-title">
          <div className="n4-container n4-about-grid">
            <div>
              <p className="n4-overline">About me</p>
              <h2 id="about-title">A little background.</h2>
            </div>
            <div className="n4-about-copy">
              <p>
                I grew up in Charleston, South Carolina, and got my ham license in 2016
                when I was 12. Eight years later, Billy, AA4NU, invited me to operate
                from his station for Phone Sweepstakes. It was my first time running
                a frequency on SSB. Instead of tuning around looking for someone to work,
                I called CQ and let them find me.
              </p>
              <p>
                In 2025 I joined the PJ2 youth DXpedition to Curaçao. In March 2026,
                I helped set up camp for the 3Y0K Bouvet Island expedition.
                A few months later, Willow Mauldin, W7WLW, and I competed in the World
                Radiosport Team Championship in the UK as MB4X. If you worked us,
                you can <a href="/projects/mb4x-radio-archive/">listen back to our contact</a>.
              </p>
              <p>
                I owe a lot to the hams who made room for me at their stations. These days I get to help other people get started
                through my work with teachers and instructors at ARRL. I also serve
                on the board of the Northern California DX Foundation, where I help
                review requests for DXpedition funding.
              </p>
              <p>
                Off the air, I cook, fish, and camp. I also have a bad habit of
                turning something that could have been a spreadsheet into its own
                software project.
              </p>
            </div>
          </div>
        </section>

        <section className="n4-elsewhere n4-container" id="elsewhere" aria-labelledby="elsewhere-title">
          <div>
            <p className="n4-overline">Elsewhere</p>
            <h2 id="elsewhere-title">Find me around.</h2>
          </div>
          <div className="n4-links">
            <a href="https://github.com/MaxFreedman">GitHub <span aria-hidden="true">↗</span></a>
            <a href="https://www.arrl.org/meet-the-education-staff">ARRL <span aria-hidden="true">↗</span></a>
            <a href="https://www.ncdxf.org/">NCDXF <span aria-hidden="true">↗</span></a>
            <a href="mailto:max@n4ml.net">Email me <span aria-hidden="true">↗</span></a>
          </div>
        </section>
      </main>

      <footer className="n4-footer">
        <div className="n4-container n4-footer-inner">
          <span>© {new Date().getFullYear()} Max Freedman · N4ML</span>
          <span>73, and thanks for stopping by.</span>
        </div>
      </footer>
    </div>
  );
}
