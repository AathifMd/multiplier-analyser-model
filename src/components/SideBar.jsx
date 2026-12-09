import { NavLink } from "react-router-dom";

function SideBar() {
  return (
    <aside className="sidebar">
      <div className="brand-wrap">
        <div className="brand-mark">Z</div>
        <div>
          <div className="brand-name">ZENTRA</div>
          <div className="brand-subtitle">VLSI Intelligence</div>
        </div>
      </div>

      <nav className="nav-section" aria-label="Main navigation">
        <p className="nav-title">MAIN MENU</p>

        <NavLink to="/" end className="nav-link">
          <span aria-hidden="true"></span>
          Overview
        </NavLink>

        <NavLink to="/report-analyzer" className="nav-link">
          <span aria-hidden="true"></span>
          Report Analyzer
        </NavLink>

        <NavLink to="/prediction" className="nav-link">
          <span aria-hidden="true"></span>
          Prediction
        </NavLink>
      </nav>

      <div className="sidebar-footer">
        <div className="status-dot" aria-hidden="true" />
        <div>
          <strong>ZENTRA</strong>
          <p>VLSI synthesis platform</p>
        </div>
      </div>
    </aside>
  );
}

export default SideBar;