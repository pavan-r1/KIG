import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, FileText, Plus, Trash2 } from "lucide-react";
import BrandLogo from "../../components/BrandLogo";
import { registerFarmerComplete } from "../../services/authService";
import { languages, useLanguage, type LanguageCode } from "../../i18n";
import "./Auth.css";

type LandDocumentType = "rtc_pahani" | "ownership_tenancy" | "id_proof" | "bank_proof" | "crop_policy";
type LandParcel = {
  survey_number: string;
  village: string;
  taluk: string;
  district: string;
  state: string;
  area_acres: string;
  soil_type: string;
  irrigation_source: string;
  documents: Partial<Record<LandDocumentType, File>>;
};
const documentFields: { type: LandDocumentType; label: string; required?: boolean }[] = [
  { type: "rtc_pahani", label: "RTC / Pahani", required: true },
  { type: "ownership_tenancy", label: "Land ownership / tenancy proof", required: true },
  { type: "id_proof", label: "ID proof" },
  { type: "bank_proof", label: "Bank proof" },
  { type: "crop_policy", label: "Crop / policy document" },
];
const blankParcel = (): LandParcel => ({ survey_number: "", village: "", taluk: "", district: "", state: "Karnataka", area_acres: "", soil_type: "", irrigation_source: "", documents: {} });

export default function RegisterPage() {
  const navigate = useNavigate();
  const { language, t, setLanguage } = useLanguage();
  const [form, setForm] = useState({ full_name: "", phone_number: "", email: "", password: "", preferred_language: language, father_or_guardian_name: "", village: "", taluk: "", district: "", state: "Karnataka", postal_code: "" });
  const [lands, setLands] = useState<LandParcel[]>([blankParcel()]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function updateField(field: keyof typeof form, value: string) {
    setForm((previous) => ({ ...previous, [field]: value }));
  }
  function updateLand(index: number, field: keyof Omit<LandParcel, "documents">, value: string) {
    setLands((previous) => previous.map((land, i) => i === index ? { ...land, [field]: value } : land));
  }
  function updateDocument(index: number, type: LandDocumentType, file?: File) {
    setLands((previous) => previous.map((land, i) => i === index ? { ...land, documents: { ...land.documents, [type]: file } } : land));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    for (const [index, land] of lands.entries()) {
      if (!land.documents.rtc_pahani || !land.documents.ownership_tenancy) {
        setError(`${t("parcel")} ${index + 1}: ${t("landDocumentsRequired")}`);
        return;
      }
    }
    setLoading(true);
    try {
      const request = new FormData();
      request.append("registration", JSON.stringify({
        ...form,
        email: form.email.trim() || null,
        lands: lands.map((land) => ({
          survey_number: land.survey_number || null,
          village: land.village,
          taluk: land.taluk,
          district: land.district,
          state: land.state,
          area_acres: Number(land.area_acres),
          soil_type: land.soil_type || null,
          irrigation_source: land.irrigation_source || null,
        })),
      }));
      const manifest: { land_index: number; file_index: number; document_type: LandDocumentType }[] = [];
      lands.forEach((land, landIndex) => {
        for (const { type } of documentFields) {
          const file = land.documents[type];
          if (!file) continue;
          const fileIndex = manifest.length;
          manifest.push({ land_index: landIndex, file_index: fileIndex, document_type: type });
          request.append("land_documents", file, file.name);
        }
      });
      request.append("document_manifest", JSON.stringify(manifest));
      await registerFarmerComplete(request);
      navigate("/login/farmer", { state: { message: t("registrationSuccess") } });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  }

  return <div className="auth-page register-page"><div className="auth-card register-card register-card-wide">
    <Link to="/" className="auth-back"><ArrowLeft size={17} /> {t("backToKig")}</Link>
    <div className="auth-logo"><BrandLogo size={38} /></div>
    <h1>{t("registrationTitle")}</h1>
    <p className="auth-subtitle">{t("registrationSubtitle")}</p>
    <form onSubmit={handleSubmit}>
      <section className="register-section"><div className="register-section-heading"><span>01</span><div><h2>{t("farmerDetails")}</h2><p>{t("accountContact")}</p></div></div>
        <div className="register-field-grid">
          <label>{t("fullName")}<input value={form.full_name} onChange={(e) => updateField("full_name", e.target.value)} autoComplete="name" required minLength={2} maxLength={150} /></label>
          <label>{t("phoneNumber")}<input type="tel" value={form.phone_number} onChange={(e) => updateField("phone_number", e.target.value)} placeholder="10-digit phone number" required pattern="\+?[0-9]{10,19}" /></label>
          <label>{t("email")} <span>({t("optional")})</span><input type="email" value={form.email} onChange={(e) => updateField("email", e.target.value)} autoComplete="email" /></label>
          <label>{t("password")}<input type="password" value={form.password} onChange={(e) => updateField("password", e.target.value)} autoComplete="new-password" required minLength={8} /></label>
          <label>{t("preferredLanguage")}<select value={form.preferred_language} onChange={(e) => { updateField("preferred_language", e.target.value); setLanguage(e.target.value as LanguageCode); }}>{languages.map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select></label>
          <label>{t("guardianName")} <span>({t("optional")})</span><input value={form.father_or_guardian_name} onChange={(e) => updateField("father_or_guardian_name", e.target.value)} /></label>
          <label>Village<input value={form.village} onChange={(e) => updateField("village", e.target.value)} required /></label>
          <label>{t("taluk")}<input value={form.taluk} onChange={(e) => updateField("taluk", e.target.value)} required /></label>
          <label>District<input value={form.district} onChange={(e) => updateField("district", e.target.value)} required /></label>
          <label>State<input value={form.state} onChange={(e) => updateField("state", e.target.value)} required /></label>
          <label>{t("postalCode")}<input value={form.postal_code} onChange={(e) => updateField("postal_code", e.target.value)} required minLength={4} maxLength={10} /></label>
        </div>
      </section>

      <section className="register-section"><div className="register-section-heading"><span>02</span><div><h2>{t("landAndDocuments")}</h2><p>{t("landDocumentsRequired")}</p></div></div>
        <div className="register-land-list">{lands.map((land, index) => <fieldset className="register-land-card" key={index}>
          <legend>{t("parcel")} {index + 1}</legend>
          {lands.length > 1 && <button type="button" className="register-remove-land" onClick={() => setLands((items) => items.filter((_, i) => i !== index))}><Trash2 size={15} /> {t("removeParcel")}</button>}
          <div className="register-field-grid">
            <label>{t("surveyNumberOptional")}<input value={land.survey_number} onChange={(e) => updateLand(index, "survey_number", e.target.value)} /></label>
            <label>{t("areaAcres")}<input type="number" min="0.01" max="100000" step="0.01" value={land.area_acres} onChange={(e) => updateLand(index, "area_acres", e.target.value)} required /></label>
            <label>Village<input value={land.village} onChange={(e) => updateLand(index, "village", e.target.value)} required /></label>
            <label>{t("taluk")}<input value={land.taluk} onChange={(e) => updateLand(index, "taluk", e.target.value)} required /></label>
            <label>District<input value={land.district} onChange={(e) => updateLand(index, "district", e.target.value)} required /></label>
            <label>State<input value={land.state} onChange={(e) => updateLand(index, "state", e.target.value)} required /></label>
            <label>{t("soilType")} <span>({t("optional")})</span><input value={land.soil_type} onChange={(e) => updateLand(index, "soil_type", e.target.value)} /></label>
            <label>{t("irrigationSource")} <span>({t("optional")})</span><input value={land.irrigation_source} onChange={(e) => updateLand(index, "irrigation_source", e.target.value)} /></label>
          </div>
          <div className="register-documents"><h3><FileText size={16} /> {t("uploadedDocuments")} · {t("parcel")} {index + 1}</h3><div className="register-field-grid">{documentFields.map(({ type, required }) => <label key={type}>{t(`documentType_${type}`)}{required && <span> ({t("required")})</span>}<input type="file" accept=".pdf,.jpg,.jpeg,.png" required={required} onChange={(e) => updateDocument(index, type, e.currentTarget.files?.[0])} /><small>{t("fileHint")}</small></label>)}</div></div>
        </fieldset>)}</div>
        <button type="button" className="register-add-land" onClick={() => setLands((items) => [...items, blankParcel()])}><Plus size={16} /> {t("addAnotherParcel")}</button>
      </section>
      {error && <div className="auth-error" role="alert">{error}</div>}
      <button className="auth-submit" type="submit" disabled={loading}>{loading ? t("submittingRegistration") : t("createAccount")}</button>
    </form>
    <p className="auth-switch">{t("alreadyAccount")} <Link to="/login/farmer">{t("signIn")}</Link></p>
  </div></div>;
}
