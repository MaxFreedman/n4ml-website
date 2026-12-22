import { useEffect } from "react";

/** Shared by the homepage and the whitepapers. `home` is "" on the homepage itself. */
export default function SiteHeader({ home = "" }: { home?: string }) {
  // The browser looks for #sections before React has drawn them.
  useEffect(() => {
    if (window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ behavior: "instant" });
  }, []);
  return (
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
          <a href={`${home}#projects`}>Projects</a>
          <a href={`${home}#whitepapers`}>Whitepapers</a>
          <a href={`${home}#about`}>About</a>
          <a className="n4-nav-last" href={`${home}#elsewhere`}>Elsewhere</a>
        </nav>
      </div>
    </header>
  );
}
