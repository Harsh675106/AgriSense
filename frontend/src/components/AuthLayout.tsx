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
              <span>Crop cycles from Sentinel-2 and district crop statistics, confirmed by you</span>
            </div>
          </li>
          <li>
            <Droplets />
            <div>
              <strong>Crop water stress</strong>
              <span>Compared with your field's own past years, plus a soil water balance</span>
            </div>
          </li>
          <li>
            <CloudSun />
            <div>
              <strong>Irrigation date and amount</strong>
              <span>FAO-56 crop water use with the 7-day forecast</span>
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
