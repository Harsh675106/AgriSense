import React, { useState, useEffect } from "react";
import { CheckCircle, AlertCircle, LogOut } from "lucide-react";
import ApiService from "../services/api";
import { clearAllAnalysisCache } from "../utils/analysisCache";
import { useFieldContext } from "../layouts/DashboardLayout";
import { useNavigate } from "react-router-dom";

const Settings: React.FC = () => {
  const navigate = useNavigate();
  const { areaUnit, setAreaUnit } = useFieldContext();

  const [profile, setProfile] = useState<{ name: string; email: string } | null>(null);
  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");

  const [isLoading, setIsLoading] = useState(false);
  const [pwdError, setPwdError] = useState<string | null>(null);
  const [pwdSuccess, setPwdSuccess] = useState<string | null>(null);

  useEffect(() => {
    ApiService.getMe()
      .then((data) => setProfile(data))
      .catch((err) => console.error("Error loading user profile:", err));
  }, []);

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!oldPassword || !newPassword || !confirmNewPassword) {
      setPwdError("Please fill in all security fields.");
      return;
    }
    if (newPassword.length < 6) {
      setPwdError("New password must be at least 6 characters.");
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPwdError("New passwords do not match.");
      return;
    }

    setIsLoading(true);
    setPwdError(null);
    setPwdSuccess(null);

    try {
      await ApiService.changePassword(oldPassword, newPassword);
      setPwdSuccess("Password updated successfully!");
      setOldPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
    } catch (err: any) {
      setPwdError(err.message || "Failed to change password. Make sure old password is correct.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleLogout = () => {
    ApiService.logout();
    clearAllAnalysisCache();
    localStorage.removeItem("agrisense_selected_field");
    localStorage.removeItem("agrisense_active_field_id");
    navigate("/");
  };

  return (
    <div className="settings-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="page-subtitle">Manage your profile, display preferences and account security.</p>
        </div>
      </div>

      <section className="settings-section">
        <div className="settings-section-intro">
          <h3>Profile</h3>
          <p>Your account identity.</p>
        </div>
        <div className="settings-section-body">
          {profile ? (
            <div className="profile-grid">
              <div className="field-group">
                <span className="field-label">Full name</span>
                <div className="info-box">{profile.name}</div>
              </div>
              <div className="field-group">
                <span className="field-label">Email</span>
                <div className="info-box">{profile.email}</div>
              </div>
            </div>
          ) : (
            <div className="profile-grid">
              <div className="loading-skeleton" style={{ height: 62 }} />
              <div className="loading-skeleton" style={{ height: 62 }} />
            </div>
          )}
        </div>
      </section>

      <section className="settings-section">
        <div className="settings-section-intro">
          <h3>Preferences</h3>
          <p>How measurements are shown across AgriSense.</p>
        </div>
        <div className="settings-section-body">
          <div className="settings-row">
            <div className="settings-row-label">
              <strong>Area unit</strong>
              <span>Used for field size everywhere in the app.</span>
            </div>
            <div className="unit-toggle" role="group" aria-label="Area unit">
              <button
                type="button"
                onClick={() => setAreaUnit("hectares")}
                className={`unit-btn ${areaUnit === "hectares" ? "active" : ""}`}
                aria-pressed={areaUnit === "hectares"}
              >
                Hectares
              </button>
              <button
                type="button"
                onClick={() => setAreaUnit("acres")}
                className={`unit-btn ${areaUnit === "acres" ? "active" : ""}`}
                aria-pressed={areaUnit === "acres"}
              >
                Acres
              </button>
            </div>
          </div>
        </div>
      </section>

      <section className="settings-section">
        <div className="settings-section-intro">
          <h3>Password</h3>
          <p>Use at least 6 characters. You'll stay signed in on this device.</p>
        </div>
        <div className="settings-section-body">
          {pwdError && (
            <div className="alert-container alert-danger" role="alert">
              <AlertCircle size={16} />
              <span>{pwdError}</span>
            </div>
          )}

          {pwdSuccess && (
            <div className="alert-container alert-success" role="status">
              <CheckCircle size={16} />
              <span>{pwdSuccess}</span>
            </div>
          )}

          <form className="settings-section-body" onSubmit={handlePasswordChange}>
            <div className="field-group">
              <label className="field-label" htmlFor="pwd-current">Current password</label>
              <input
                id="pwd-current"
                type="password"
                autoComplete="current-password"
                value={oldPassword}
                onChange={(e) => setOldPassword(e.target.value)}
                required
                disabled={isLoading}
              />
            </div>
            <div className="profile-grid">
              <div className="field-group">
                <label className="field-label" htmlFor="pwd-new">New password</label>
                <input
                  id="pwd-new"
                  type="password"
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                  disabled={isLoading}
                />
              </div>
              <div className="field-group">
                <label className="field-label" htmlFor="pwd-confirm">Confirm new password</label>
                <input
                  id="pwd-confirm"
                  type="password"
                  autoComplete="new-password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  required
                  disabled={isLoading}
                />
              </div>
            </div>
            <div>
              <button type="submit" className="btn" disabled={isLoading}>
                {isLoading ? "Updating…" : "Update password"}
              </button>
            </div>
          </form>
        </div>
      </section>

      <section className="settings-section settings-section--danger">
        <div className="settings-section-intro">
          <h3>Session</h3>
          <p>Sign out of AgriSense on this browser.</p>
        </div>
        <div className="settings-section-body" style={{ justifyContent: "center" }}>
          <div>
            <button type="button" onClick={handleLogout} className="btn btn-danger-ghost">
              <LogOut size={16} />
              Log out
            </button>
          </div>
        </div>
      </section>
    </div>
  );
};

export default Settings;
