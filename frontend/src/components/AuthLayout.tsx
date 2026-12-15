import React from "react";
import { Satellite, Droplets, CloudSun } from "lucide-react";
import LeafMark from "./LeafMark";
import { Link } from "react-router-dom";

const AuthLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="auth-shell">
    <aside className="auth-aside">
      <Link to="/" className="auth-aside-brand">
        <span className="brand-mark"><LeafMark /></span>
        <span>AgriSense</span>
      </Link>

      <div className="auth-aside-copy">
        <h2>Satellite insight for every field you farm.</h2>
        <p>Draw a field once. AgriSense identifies the crop, tracks its growth and flags moisture stress early.</p>
        <ul className="auth-features">
          <li>
            <Satellite />
            <div>
              <strong>Crop classification</strong>
              <span>Sentinel-2 phenology and ground-truth signals</span>
            </div>
          </li>
          <li>
            <Droplets />
            <div>
              <strong>Moisture stress score</strong>
              <span>NDMI, VCI, radar and land-surface temperature</span>
            </div>
          </li>
          <li>
            <CloudSun />
            <div>
              <strong>Irrigation-ready weather</strong>
              <span>Field-level forecast, ET and rainfall outlook</span>
            </div>
          </li>
        </ul>
      </div>

      <div className="auth-aside-foot">Built for Punjab farmland · Sentinel-1 · Sentinel-2 · Landsat 8/9</div>
    </aside>

    <main className="auth-main">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="brand-mark"><LeafMark /></span>
          AgriSense
        </div>
        {children}
      </div>
    </main>
  </div>
);

export default AuthLayout;
