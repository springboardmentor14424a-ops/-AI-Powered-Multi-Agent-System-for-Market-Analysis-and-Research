import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import "./Navbar.css";

const TABS = [
    {
        id: "dashboard",
        label: "Dashboard",
        icon: (
            <>
                <rect x="3" y="3" width="7" height="9" rx="2" />
                <rect x="14" y="3" width="7" height="5" rx="2" />
                <rect x="14" y="12" width="7" height="9" rx="2" />
                <rect x="3" y="16" width="7" height="5" rx="2" />
            </>
        )
    },
    {
        id: "watchlist",
        label: "Watchlist",
        icon: (
            <path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z" />
        )
    },
    {
        id: "technical",
        label: "Technical Agent",
        icon: (
            <>
                <path d="M3 17l6-6 4 4 8-8" />
                <path d="M14 7h7v7" />
                <path d="M3 21h18" />
            </>
        )
    },
    {
        id: "news",
        label: "News & Sentiment",
        icon: (
            <>
                <path d="M4 4h16v16H4z" />
                <path d="M8 8h8M8 12h8M8 16h5" />
            </>
        )
    },
    {
        id: "risk",
        label: "Risk Analysis",
        icon: (
            <>
                <path d="M12 3L2.5 20h19L12 3z" />
                <path d="M12 9v5" />
                <path d="M12 17h.01" />
            </>
        )
    },
    {
        id: "supervisor",
        label: "Supervisor",
        icon: (
            <>
                <circle cx="12" cy="12" r="3" />
                <circle cx="12" cy="5" r="2" />
                <circle cx="5" cy="17" r="2" />
                <circle cx="19" cy="17" r="2" />
                <path d="M12 7v2M10 14l-4 2M14 14l4 2" />
            </>
        )
    },
    {
        id: "report",
        label: "Report",
        icon: (
            <>
                <path d="M6 3h9l5 5v13H6z" />
                <path d="M14 3v6h6" />
                <path d="M9 13h8M9 17h8" />
            </>
        )
    }
];

// NSE trades Mon-Fri, 9:15 to 15:30 IST
function isNseOpen() {
    const now = new Date(
        new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" })
    );
    const minutes = now.getHours() * 60 + now.getMinutes();
    const day = now.getDay();
    return day > 0 && day < 6 && minutes >= 555 && minutes <= 930;
}

function Navbar({ user, activeView, onChange, onLogout }) {
    const tabRefs = useRef({});
    const menuRef = useRef(null);

    const [hovered, setHovered] = useState(null);
    const [glider, setGlider] = useState({ left: 0, width: 0 });
    const [compact, setCompact] = useState(false);
    const [menuOpen, setMenuOpen] = useState(false);

    const marketOpen = useMemo(isNseOpen, []);
    const target = hovered || activeView;

    // Slide the highlight under the hovered (or active) tab
    useLayoutEffect(() => {
        const move = () => {
            const el = tabRefs.current[target];
            if (el) setGlider({ left: el.offsetLeft, width: el.offsetWidth });
        };

        move();
        document.fonts?.ready.then(move);
        window.addEventListener("resize", move);

        return () => window.removeEventListener("resize", move);
    }, [target]);

    // Shrink the bar once the page scrolls
    useEffect(() => {
        const onScroll = () => setCompact(window.scrollY > 40);
        window.addEventListener("scroll", onScroll, { passive: true });
        return () => window.removeEventListener("scroll", onScroll);
    }, []);

    // Close the profile menu on outside click or Escape
    useEffect(() => {
        const onClick = (e) => {
            if (!menuRef.current?.contains(e.target)) setMenuOpen(false);
        };
        const onKey = (e) => e.key === "Escape" && setMenuOpen(false);

        document.addEventListener("click", onClick);
        document.addEventListener("keydown", onKey);

        return () => {
            document.removeEventListener("click", onClick);
            document.removeEventListener("keydown", onKey);
        };
    }, []);

    const initial = user?.full_name?.trim()?.[0]?.toUpperCase() || "U";

    return (
        <nav className={`nb-dock ${compact ? "compact" : ""}`} aria-label="Main">
            <button
                type="button"
                className="nb-brand"
                onClick={() => onChange("dashboard")}
                aria-label="Market Research AI home"
            >
                <i>
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M12 2l2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4z" />
                    </svg>
                </i>
                Market Research <b>AI</b>
            </button>

            <div className="nb-tabs" onMouseLeave={() => setHovered(null)}>
                <span
                    className="nb-glider"
                    style={{
                        width: glider.width,
                        transform: `translateX(${glider.left}px)`
                    }}
                />

                {TABS.map((tab) => (
                    <button
                        key={tab.id}
                        type="button"
                        ref={(el) => (tabRefs.current[tab.id] = el)}
                        className={`nb-tab ${target === tab.id ? "under" : ""}`}
                        aria-current={activeView === tab.id ? "page" : undefined}
                        onMouseEnter={() => setHovered(tab.id)}
                        onFocus={() => setHovered(tab.id)}
                        onBlur={() => setHovered(null)}
                        onClick={() => onChange(tab.id)}
                    >
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            {tab.icon}
                        </svg>
                        <span>{tab.label}</span>
                    </button>
                ))}
            </div>

            <div className="nb-status">
                <i className={`nb-pulse ${marketOpen ? "" : "off"}`} />
                <span>{marketOpen ? "NSE open" : "NSE closed"}</span>
            </div>

            <div className="nb-me" ref={menuRef}>
                <button
                    type="button"
                    className="nb-avatar"
                    onClick={() => setMenuOpen((open) => !open)}
                    aria-haspopup="true"
                    aria-expanded={menuOpen}
                    aria-label="Account menu"
                >
                    {initial}
                </button>

                <div className={`nb-menu ${menuOpen ? "open" : ""}`}>
                    <strong>{user?.full_name}</strong>
                    <p>{user?.email}</p>
                    <button type="button" className="nb-logout" onClick={onLogout}>
                        Logout
                    </button>
                </div>
            </div>
        </nav>
    );
}

export default Navbar;