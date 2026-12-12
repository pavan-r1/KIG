import { useEffect, useState, type FormEvent } from "react";
import DashboardLayout from "../../components/DashboardLayout";
import { useAuth } from "../../context/useAuth";
import { apiRequest } from "../../services/api";
import { API_BASE_URL } from "../../services/api";
import { useLanguage } from "../../i18n";

type Profile = { id: number; father_or_guardian_name: string | null; village: string | null; taluk: string | null; district: string | null; state: string; postal_code: string | null; total_land_acres: number | string | null };
type LandDocument = { id: number; document_type: string; original_filename: string; mime_type: string | null; uploaded_at: string };
type Land = { id: number; survey_number: string | null; village: string; taluk: string; district: string; area_acres: number; state: string; documents: LandDocument[] };
type Crop = { id: number; land_id: number; crop_name: string; crop_variety: string | null; cultivated_area_acres: number; status: string };
type FormValues = Pick<Profile, "father_or_guardian_name" | "village" | "taluk" | "district" | "state" | "postal_code">;

export default function FarmerProfilePage() {
  const { user, token } = useAuth();
  const { t } = useLanguage();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [lands, setLands] = useState<Land[]>([]);
  const [crops, setCrops] = useState<Crop[]>([]);
  const [form, setForm] = useState<FormValues>({ father_or_guardian_name: "", village: "", taluk: "", district: "", state: "Karnataka", postal_code: "" });
  const [landForm, setLandForm] = useState({ survey_number: "", village: "", taluk: "", district: "", state: "Karnataka", area_acres: "" });
  const [cropForm, setCropForm] = useState({ land_id: "", crop_name: "", cultivated_area_acres: "" });
  const [busy, setBusy] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    let active = true;
    void Promise.all([
      apiRequest<Profile>("/api/v1/farmer/profile", {}, token),
      apiRequest<Land[]>("/api/v1/farmer/lands", {}, token),
      apiRequest<Crop[]>("/api/v1/farmer/crops", {}, token),
    ]).then(([p, l, c]) => {
      if (!active) return;
      setProfile(p); setLands(l); setCrops(c);
      setForm({ father_or_guardian_name: p.father_or_guardian_name || "", village: p.village || "", taluk: p.taluk || "", district: p.district || "", state: p.state || "Karnataka", postal_code: p.postal_code || "" });
    }).catch((e: unknown) => { if (active) setError(e instanceof Error ? e.message : "Could not load your profile."); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [token]);

  async function save(e: FormEvent) {
    e.preventDefault(); if (!token || saving) return;
    setSaving(true); setError(""); setMessage("");
    try {
      const updated = await apiRequest<Profile>("/api/v1/farmer/profile", { method: "PATCH", body: JSON.stringify(form) }, token);
      setProfile(updated); setMessage(t("profileSaved")); setEditing(false);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save your profile."); }
    finally { setSaving(false); }
  }

  async function downloadDocument(landId: number, doc: LandDocument) {
    if (!token) return;
    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/farmer/lands/${landId}/documents/${doc.id}/download`, { headers: { Authorization: `Bearer ${token}` } });
      if (!response.ok) throw new Error(t("documentDownloadError"));
      const file = await response.blob();
      const url = URL.createObjectURL(file);
      const anchor = window.document.createElement("a");
      anchor.href = url; anchor.download = doc.original_filename; anchor.click();
      URL.revokeObjectURL(url);
    } catch (e) { setError(e instanceof Error ? e.message : t("documentDownloadError")); }
  }

  async function addLand(e: FormEvent) {
    e.preventDefault(); if (!token) return; setSaving(true); setError(""); setMessage("");
    try {
      const created = await apiRequest<Land>("/api/v1/farmer/lands", { method: "POST", body: JSON.stringify({ ...landForm, survey_number: landForm.survey_number || null, area_acres: Number(landForm.area_acres) }) }, token);
      setLands((old) => [created, ...old]); setLandForm({ survey_number: "", village: "", taluk: "", district: "", state: "Karnataka", area_acres: "" }); setMessage("Land parcel added to your account.");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not add land parcel."); }
    finally { setSaving(false); }
  }

  async function addCrop(e: FormEvent) {
    e.preventDefault(); if (!token || !cropForm.land_id) return; setSaving(true); setError(""); setMessage("");
    try {
      const created = await apiRequest<Crop>(`/api/v1/farmer/lands/${cropForm.land_id}/crops`, { method: "POST", body: JSON.stringify({ crop_name: cropForm.crop_name, cultivated_area_acres: Number(cropForm.cultivated_area_acres), status: "growing" }) }, token);
      setCrops((old) => [created, ...old]); setCropForm({ land_id: cropForm.land_id, crop_name: "", cultivated_area_acres: "" }); setMessage("Crop record added to your account.");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not add crop record."); }
    finally { setSaving(false); }
  }

  return <DashboardLayout role="farmer" title={t("profile")} subtitle={t("profileSubtitle")}>
    {busy ? <p>{t("loading")}</p> : <div className="farmer-profile-page">
      <section className="profile-card profile-sequence">
        <div className="profile-card-top"><div className="profile-avatar">{user?.full_name?.slice(0, 1).toUpperCase()}</div><div><h2>{user?.full_name}</h2><p>{user?.phone_number} · {user?.email || t("emailNotProvided")}</p></div><span className={user?.is_verified ? "profile-verified" : "profile-pending"}>{user?.is_verified ? t("verified") : t("pending")}</span></div>
        <div className="profile-step"><span className="profile-step-number">01</span><div className="profile-step-content"><div className="profile-step-heading"><h3>{t("accountDetails")}</h3><button type="button" className="profile-edit-toggle" onClick={() => { setEditing((value) => !value); setError(""); }}>{editing ? t("cancel") : t("edit")}</button></div><div className="profile-detail-grid"><div><small>{t("farmerId")}</small><strong>{profile?.id || "—"}</strong></div><div><small>{t("email")}</small><strong>{user?.email || "—"}</strong></div><div><small>{t("phoneNumber")}</small><strong>{user?.phone_number || "—"}</strong></div><div><small>{t("verification")}</small><strong>{user?.is_verified ? t("verified") : t("pending")}</strong></div></div></div></div>
        <div className="profile-step"><span className="profile-step-number">02</span><div className="profile-step-content"><h3>{t("farmLocation")}</h3>{editing ? <form className="profile-edit-form" onSubmit={save}><div className="profile-form-grid">{([["father_or_guardian_name", t("guardianName")], ["village", t("village")], ["taluk", t("taluk")], ["district", t("district")], ["state", t("state")], ["postal_code", t("postalCode")]] as const).map(([key, label]) => <label key={key}>{label}<input value={form[key] || ""} onChange={(e) => setForm((old) => ({ ...old, [key]: e.target.value }))} /></label>)}</div><button type="submit" disabled={saving}>{saving ? t("loading") : t("saveProfile")}</button></form> : <div className="profile-detail-grid">{([[t("guardianName"), profile?.father_or_guardian_name], [t("village"), profile?.village], [t("taluk"), profile?.taluk], [t("district"), profile?.district], [t("state"), profile?.state], [t("postalCode"), profile?.postal_code]] as const).map(([label, value]) => <div key={label}><small>{label}</small><strong>{value || "—"}</strong></div>)}</div>}</div></div>
        <div className="profile-step"><span className="profile-step-number">03</span><div className="profile-step-content"><h3>{t("landAndDocuments")}</h3><p className="profile-muted">{t("landAcreageTotal")}: {profile?.total_land_acres ?? lands.reduce((sum, land) => sum + Number(land.area_acres || 0), 0)} {t("acres")}</p>{lands.length ? <div className="profile-parcels">{lands.map((land) => <article className="profile-parcel" key={land.id}><div className="profile-parcel-heading"><strong>{land.survey_number || `${land.village}, ${land.district}`}</strong><span>{land.area_acres} {t("acres")} · {land.state}</span></div><p>{land.village}, {land.taluk}, {land.district}</p><h4>{t("uploadedDocuments")}</h4>{land.documents?.length ? <ul className="profile-document-list">{land.documents.map((document) => <li key={document.id}><span><strong>{t(`documentType_${document.document_type}`) === `documentType_${document.document_type}` ? document.document_type.replaceAll("_", " ") : t(`documentType_${document.document_type}`)}</strong><small>{document.original_filename}</small></span><button type="button" onClick={() => void downloadDocument(land.id, document)}>{t("download")}</button></li>)}</ul> : <p className="profile-muted">{t("noDocuments")}</p>}</article>)}</div> : <p className="profile-muted">{t("noLandRecords")}</p>}</div></div>
        <div className="profile-step"><span className="profile-step-number">04</span><div className="profile-step-content"><h3>{t("crops")}</h3>{crops.length ? <div className="profile-records">{crops.map((crop) => <article key={crop.id}><strong>{crop.crop_name}{crop.crop_variety ? ` · ${crop.crop_variety}` : ""}</strong><span>{crop.cultivated_area_acres} {t("acres")} · {crop.status}</span></article>)}</div> : <p className="profile-muted">{t("noCropRecords")}</p>}</div></div>
        {(message || error) && <p className={error ? "profile-error" : "profile-success"} role={error ? "alert" : "status"}>{error || message}</p>}
        <details className="profile-additional"><summary>{t("manageLandAndCrops")}</summary><form className="profile-inline-form" onSubmit={addLand}><h3>{t("addLandParcel")}</h3><div className="profile-form-grid">{([["village", t("village")], ["taluk", t("taluk")], ["district", t("district")], ["state", t("state")], ["survey_number", t("surveyNumberOptional")], ["area_acres", t("areaAcres")]] as const).map(([key, label]) => <label key={key}>{label}<input required={key !== "survey_number"} type={key === "area_acres" ? "number" : "text"} min={key === "area_acres" ? "0.01" : undefined} step={key === "area_acres" ? "0.01" : undefined} value={landForm[key]} onChange={(e) => setLandForm((old) => ({ ...old, [key]: e.target.value }))} /></label>)}</div><button type="submit" disabled={saving || !landForm.area_acres}>{saving ? t("loading") : t("addLand")}</button></form><form className="profile-inline-form" onSubmit={addCrop}><h3>{t("addCropRecord")}</h3><div className="profile-form-grid"><label>{t("landParcel")}<select required value={cropForm.land_id} onChange={(e) => setCropForm((old) => ({ ...old, land_id: e.target.value }))}><option value="">{t("chooseParcel")}</option>{lands.map((land) => <option key={land.id} value={land.id}>{land.survey_number || `${land.village}, ${land.district}`} · {land.area_acres} {t("acres")}</option>)}</select></label><label>{t("cropName")}<input required value={cropForm.crop_name} onChange={(e) => setCropForm((old) => ({ ...old, crop_name: e.target.value }))} /></label><label>{t("cultivatedAreaAcres")}<input required type="number" min="0.01" step="0.01" value={cropForm.cultivated_area_acres} onChange={(e) => setCropForm((old) => ({ ...old, cultivated_area_acres: e.target.value }))} /></label></div><button type="submit" disabled={saving || !lands.length}>{saving ? t("loading") : t("addCrop")}</button></form></details>
      </section>
    </div>}
  </DashboardLayout>;
}
