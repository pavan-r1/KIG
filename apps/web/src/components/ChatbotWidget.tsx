import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { MessageSquare, Mic, Minus, RotateCcw, Send, Square, Volume2, VolumeX, X } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { apiRequest } from "../services/api";
import { speechAdapter, type SpeechHandle } from "../services/speech";
import { publishConversationalClaimDraft } from "../services/conversationalClaimDraft";
import { getCurrentLocation } from "../services/location";
import { languages, useLanguage } from "../i18n";
import "./ChatbotWidget.css";

type ChatMessage = { id: string; sender: "bot" | "user"; text: string };
function restoreMessages(key: string, greeting: string): ChatMessage[] {
  try {
    const saved = sessionStorage.getItem(key);
    if (!saved) return [{ id: "welcome", sender: "bot", text: greeting }];
    const parsed = JSON.parse(saved) as ChatMessage[];
    if (!Array.isArray(parsed)) throw new Error("Invalid saved chat");
    const seen = new Set<string>();
    return parsed.map((message, index) => {
      let id = typeof message.id === "string" ? message.id : "";
      if (!id || seen.has(id)) {
        id = `restored-${index}`;
        while (seen.has(id)) id = `${id}-copy`;
      }
      seen.add(id);
      return { ...message, id };
    });
  } catch {
    return [{ id: "welcome", sender: "bot", text: greeting }];
  }
}
type Crop = { id: number; crop_name: string; cultivated_area_acres: number };
type ClaimStep = "crop" | "crop_confirm" | "incident" | "loss" | "location" | "evidence" | "capture" | "confirm" | "submitting";
type ClaimDraft = { step: ClaimStep; crops: Crop[]; crop_id?: number; crop_name?: string; incident_type?: string; incident_description?: string; area_acres?: number; estimated_loss_amount?: number | null; policy_number?: string; gps_location?: { latitude: number; longitude: number; accuracy: number; timestamp: number } | null };
type UiAction = { type: "NAVIGATE"; path: string; intent?: string } | { type: "FILL_CLAIM_FIELD"; field: string; value?: string | number; crop_name?: string } | { type: "OPEN_CAMERA" } | { type: "CAPTURE_PHOTO" } | { type: "SUBMIT_CLAIM" };
type AssistantReply = { answer: string; action?: UiAction; sources: { title: string; source: string }[]; disclaimer: string };
const speechLocales: Record<string, string> = { en: "en-IN", kn: "kn-IN", hi: "hi-IN", te: "te-IN", ta: "ta-IN", ml: "ml-IN", mr: "mr-IN", bn: "bn-IN", gu: "gu-IN", pa: "pa-IN", or: "or-IN", ur: "ur-IN" };
const isAffirmative = (text: string) => /^(yes|yeah|submit|confirm|ಹೌದು|ಸಲ್ಲಿಸಿ|हाँ|जी|जमा करें|అవును|సమర్పించు|ஆம்|சமர்ப்பி|അതെ|होय|হ্যাঁ|હા|ਹਾਂ|ହଁ|جی|تصدیق)(\b|$)/i.test(text.trim());
const isNegative = (text: string) => /^(no|cancel|stop|ಬೇಡ|ರದ್ದು|नहीं|रद्द|కాదు|రద్దు|இல்லை|ரத்து|ഇല്ല|नको|না|ના|ਨਹੀਂ|ନା|نہیں)(\b|$)/i.test(text.trim());
const cropAliases: Record<string, string[]> = { ragi: ["ರಾಗಿ", "ರಾಗಿ", "रागी", "मंडुआ", "రాగి", "கேழ்வரகு", "ರಾಗಿ"], rice: ["ಅಕ್ಕಿ", "ಭತ್ತ", "चावल", "బియ్యం", "அரிசி", "അരി", "तांदूळ", "চাল", "ચોખા", "ਚੌਲ", "ଚାଉଳ", "چاول"], maize: ["ಮೆಕ್ಕೆಜೋಳ", "मक्का", "మొక్కజొన్న", "மக்காச்சோளம்", "ചോളം", "मका", "ভুট্টা", "મકાઈ", "ਮੱਕੀ", "ମକା", "مکئی"], tomato: ["ಟೊಮೇಟೊ", "टमाटर", "టమాటా", "தக்காளி", "തക്കാളി", "टोमॅटो", "টমেটো", "ટામેટાં", "ਟਮਾਟਰ", "ଟମାଟୋ", "ٹماٹر"] };
const localAction = (text: string): UiAction | { type: "START_CLAIM" } | null => {
  const q = text.toLocaleLowerCase();
  if (["capture photo", "take photo", "click photo", "photo tege", "ಫೋಟೋ ತೆಗ", "ಚಿತ್ರ ತೆಗ"].some((term) => q.includes(term))) return { type: "CAPTURE_PHOTO" };
  if (["open camera", "start camera", "ಕ್ಯಾಮೆರಾ ತೆರ", "ಕ್ಯಾಮೆರಾ ಓಪನ್"].some((term) => q.includes(term))) return { type: "OPEN_CAMERA" };
  if (["mandi", "market price", "market rate", "ಮಾರುಕಟ್ಟೆ ಬೆಲೆ", "ಮಂಡಿ ಬೆಲೆ"].some((term) => q.includes(term))) return { type: "NAVIGATE", path: "/farmer/mandi" };
  if (["schemes", "scheme", "yojana", "ಯೋಜನೆ", "ಸರ್ಕಾರಿ ಯೋಜನೆ"].some((term) => q.includes(term))) return { type: "NAVIGATE", path: "/farmer/schemes" };
  if (["profile", "ನನ್ನ ಪ್ರೊಫೈಲ್", "ಪ್ರೊಫೈಲ್"].some((term) => q.includes(term))) return { type: "NAVIGATE", path: "/farmer/profile" };
  if (["submit claim", "start claim", "file a claim", "nanu claim", "claim submit madbeku", "ಕ್ಲೈಮ್ ಸಲ್ಲಿಸ", "ಬೆಳೆ ವಿಮೆ"].some((term) => q.includes(term))) return { type: "START_CLAIM" };
  return null;
};

function cropMatches(input: string, registeredName: string) {
  const spoken = input.toLocaleLowerCase(); const crop = registeredName.toLocaleLowerCase();
  if (spoken.includes(crop)) return true;
  const canonical = Object.keys(cropAliases).find((name) => crop.includes(name));
  return Boolean(canonical && cropAliases[canonical].some((alias) => spoken.includes(alias.toLocaleLowerCase())));
}

export default function ChatbotWidget() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, token } = useAuth();
  const { language, t } = useLanguage();
  const storeKey = `kig-chat-${user?.id ?? "farmer"}`;
  const flowKey = `kig-claim-draft-${user?.id ?? "farmer"}`;
  const [isOpen, setIsOpen] = useState(false);
  const [isMinimized, setIsMinimized] = useState(false);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [voiceMode, setVoiceMode] = useState(false);
  const [muted, setMuted] = useState(false);
  const voiceModeRef = useRef(false);
  const voiceLanguage = speechLocales[user?.preferred_language || language] || "en-IN";
  const [error, setError] = useState("");
  const [claimDraft, setClaimDraft] = useState<ClaimDraft | null>(() => {
    try { const value = sessionStorage.getItem(flowKey); return value ? JSON.parse(value) as ClaimDraft : null; } catch { return null; }
  });
  const draftInitializedRef = useRef(false);
  const [draftHydrated, setDraftHydrated] = useState(false);
  useEffect(() => {
    if (!token || !user?.id || draftInitializedRef.current) return;
    let active = true;
    void apiRequest<{ draft: ClaimDraft | null }>("/api/v1/insurance/claim-draft", {}, token)
      .then(({ draft }) => { if (active && draft) setClaimDraft((current) => current ?? draft); })
      .catch(() => undefined)
      .finally(() => { if (active) { draftInitializedRef.current = true; setDraftHydrated(true); } });
    return () => { active = false; };
  }, [token, user?.id]);
  const [messages, setMessages] = useState<ChatMessage[]>(() => restoreMessages(storeKey, t("assistantGreeting")));
  const messagesRef = useRef(messages);
  const claimDraftRef = useRef(claimDraft);
  const messageId = useRef(Math.max(1, ...messages.map((message) => Number(message.id.match(/^m-(\d+)$/)?.[1] ?? 0) + 1)));
  const recognitionRef = useRef<SpeechHandle | null>(null);
  const messageEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => { sessionStorage.setItem(storeKey, JSON.stringify(messages.slice(-60))); }, [messages, storeKey]);
  useEffect(() => { messagesRef.current = messages; }, [messages]);
  useEffect(() => { claimDraftRef.current = claimDraft; }, [claimDraft]);
  useEffect(() => {
    if (claimDraft) sessionStorage.setItem(flowKey, JSON.stringify(claimDraft));
    else sessionStorage.removeItem(flowKey);
    if (user?.id) publishConversationalClaimDraft(user.id, claimDraft ? {
      crop_id: claimDraft.crop_id,
      crop_name: claimDraft.crop_name,
      incident_type: claimDraft.incident_type,
      incident_description: claimDraft.incident_description,
      area_acres: claimDraft.area_acres,
      estimated_loss_amount: claimDraft.estimated_loss_amount,
      policy_number: claimDraft.policy_number,
      gps_location: claimDraft.gps_location,
      step: claimDraft.step,
    } : null);
    if (!token || !draftHydrated) return;
    const timer = window.setTimeout(() => {
      void apiRequest("/api/v1/insurance/claim-draft", { method: "PUT", body: JSON.stringify({ draft: claimDraft }) }, token).catch(() => undefined);
    }, 350);
    return () => window.clearTimeout(timer);
  }, [claimDraft, draftHydrated, flowKey, token, user?.id]);
  useEffect(() => {
    const clearAfterFormSubmit = () => setClaimDraft(null);
    window.addEventListener("kig-claim-submitted", clearAfterFormSubmit);
    return () => window.removeEventListener("kig-claim-submitted", clearAfterFormSubmit);
  }, []);
  useEffect(() => { messageEndRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, sending]);
  useEffect(() => () => { recognitionRef.current?.stop(); speechAdapter.stopSpeaking(); }, []);

  const nextId = useCallback(() => `m-${messageId.current++}`, []);
  const append = useCallback((sender: ChatMessage["sender"], text: string) => {
    const next = [...messagesRef.current, { id: nextId(), sender, text }];
    messagesRef.current = next;
    setMessages(next);
  }, [nextId]);
  const localized = (key: string, english: string) => t(key) === key ? english : t(key);

  const dispatchUiAction = (action: UiAction) => {
    if (action.type === "NAVIGATE") {
      const allowed = ["/farmer/insurance", "/farmer/mandi", "/farmer/schemes", "/farmer/profile"];
      if (allowed.includes(action.path)) navigate(action.path);
      return;
    }
    const dispatch = () => window.dispatchEvent(new CustomEvent("kig-voice-action", { detail: { action: action.type, ...action } }));
    if (location.pathname !== "/farmer/insurance") {
      navigate("/farmer/insurance");
      window.setTimeout(dispatch, 350);
    } else dispatch();
  };

  const answerForStep = useCallback((step: ClaimStep) => {
    if (language === "kn") {
      const copy: Record<ClaimStep, string> = {
        crop: "ಯಾವ ನೋಂದಾಯಿತ ಬೆಳೆ ಹಾನಿಯಾಗಿದೆ? ಬೆಳೆ ಹೆಸರನ್ನು ಹೇಳಿ.",
        crop_confirm: "ನಾನು ಸರಿಯಾಗಿ ಅರ್ಥಮಾಡಿಕೊಂಡೆನೇ? ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ.",
        incident: "ನಷ್ಟಕ್ಕೆ ಕಾರಣವೇನು? ಬರ, ಅಕಾಲಿಕ ಮಳೆ, ಪ್ರವಾಹ, ಅಥವಾ ಕೀಟ/ರೋಗ ಎಂದು ಹೇಳಿ.",
        loss: "ಅಂದಾಜು ನಷ್ಟದ ಮೊತ್ತವನ್ನು ರೂಪಾಯಿಗಳಲ್ಲಿ ಹೇಳಿ.",
        location: "ನಿಮ್ಮ ಸಾಧನದ GPS ಸ್ಥಳವನ್ನು ಪರಿಶೀಲಿಸಿ ಕ್ಲೈಮ್‌ಗೆ ಸೇರಿಸಬಹುದೇ? ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ.",
        evidence: "ಹಾನಿಯ ಫೋಟೋ ತೆಗೆದುಕೊಳ್ಳಲು ಕ್ಯಾಮೆರಾ ತೆರೆಯಬೇಕೇ?",
        capture: "ಕ್ಯಾಮೆರಾ ಸಿದ್ಧವಾಗಿದೆ. ಫೋಟೋ ತೆಗೆಯಿರಿ ಎಂದು ಹೇಳಿ.",
        confirm: "ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ. ಕ್ಲೈಮ್ ಸಲ್ಲಿಸಬೇಕೇ? ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ.",
        submitting: "ನಿಮ್ಮ ಕ್ಲೈಮ್ ಸಲ್ಲಿಸಲಾಗುತ್ತಿದೆ.",
      };
      return copy[step];
    }
    const copy: Record<ClaimStep, string> = {
      crop: "Which registered crop was affected? Say its name.",
      crop_confirm: "Did I get the crop right? Say yes or no.",
      incident: "What caused the loss: drought, unseasonal rain, flood, or pest/disease?",
      loss: "What is the estimated loss amount in rupees?",
      location: "May I check your device GPS and attach it to this claim? Say yes or no.",
      evidence: "Would you like to open the camera and take a damage photo?",
      capture: "The camera is ready. Say capture photo when you are ready.",
      confirm: "Please review the details. Should I submit this claim? Say yes or no.",
      submitting: "Submitting your claim now.",
    };
    return copy[step];
  }, [language]);

  const claimSummary = useCallback((draft: ClaimDraft, photoName?: string) => {
    const crop = draft.crop_name || "—";
    const loss = Number(draft.estimated_loss_amount || 0).toLocaleString("en-IN");
    const gps = draft.gps_location ? (language === "kn" ? "GPS ಸ್ಥಳ ಸೇರಿಸಲಾಗಿದೆ" : "GPS location attached") : (language === "kn" ? "GPS ಇಲ್ಲ" : "No GPS tag");
    const photo = photoName ? `${language === "kn" ? "ಫೋಟೋ" : "Photo"}: ${photoName}` : (language === "kn" ? "ಫೋಟೋ ಸೇರಿಸಿಲ್ಲ" : "No photo attached");
    return `${language === "kn" ? "ಬೆಳೆ" : "Crop"}: ${crop}; ${language === "kn" ? "ಘಟನೆ" : "Incident"}: ${draft.incident_type || "—"}; ${language === "kn" ? "ವಿಸ್ತೀರ್ಣ" : "Area"}: ${draft.area_acres || 0} acres; ${language === "kn" ? "ಅಂದಾಜು ನಷ್ಟ" : "Estimated loss"}: ₹${loss}; ${gps}; ${photo}${draft.policy_number ? `; Policy: ${draft.policy_number}` : ""}. ${answerForStep("confirm")}`;
  }, [answerForStep, language]);

  const startClaim = async () => {
    if (!token) { append("bot", t("claimNoProfile")); return; }
    navigate("/farmer/insurance");
    setSending(true); setError("");
    try {
      const crops = await apiRequest<Crop[]>("/api/v1/farmer/crops", {}, token);
      if (!crops.length) {
        append("bot", t("claimNoCrops"));
        navigate("/farmer/profile");
        return;
      }
      const initial: ClaimDraft = { step: "crop", crops };
      setClaimDraft(initial);
      append("bot", `${localized("claimIntro", "Registered crops")}: ${crops.map((crop) => crop.crop_name).join(", ")}
${answerForStep("crop")}`);
    } catch { append("bot", t("claimCheckCrop")); }
    finally { setSending(false); }
  };

  const handleClaimAnswer = async (answer: string) => {
    const draft = claimDraftRef.current;
    if (!draft) return;
    const trimmed = answer.trim();
    const areaSlot = trimmed.match(/([0-9]+(?:\.[0-9]+)?)\s*(?:acres?|ಎಕರೆ)/i);
    if (areaSlot && draft.crop_id) {
      const area = Number(areaSlot[1]);
      if (area > 0 && area <= 100000) {
        const next = { ...draft, area_acres: area };
        setClaimDraft(next);
        append("bot", `Affected area set to ${area} acres. ${answerForStep(draft.step)}`);
        return;
      }
    }
    if (/policy/i.test(trimmed) || trimmed.includes("ಪಾಲಿಸಿ")) {
      const policy = trimmed.replace(/.*?(?:policy(?:\s*(?:number|no\.?))?|ಪಾಲಿಸಿ(?:\s*ಸಂಖ್ಯೆ)?)\s*/i, "").trim();
      if (policy) {
        setClaimDraft({ ...draft, policy_number: policy });
        append("bot", `Policy number saved. ${answerForStep(draft.step)}`);
        return;
      }
    }
    if (draft.step === "crop") {
      const matches = draft.crops.filter((crop) => cropMatches(trimmed, crop.crop_name));
      if (matches.length !== 1) {
        append("bot", `Please choose one registered crop: ${draft.crops.map((crop) => crop.crop_name).join(", ")}.`);
        return;
      }
      const crop = matches[0];
      setClaimDraft({ ...draft, crop_id: crop.id, crop_name: crop.crop_name, area_acres: crop.cultivated_area_acres, step: "crop_confirm" });
      append("bot", `I heard ${crop.crop_name} (${crop.cultivated_area_acres} acres). ${answerForStep("crop_confirm")}`);
      return;
    }
    if (draft.step === "crop_confirm") {
      if (isNegative(trimmed)) {
        setClaimDraft({ ...draft, crop_id: undefined, crop_name: undefined, area_acres: undefined, step: "crop" });
        append("bot", answerForStep("crop"));
        return;
      }
      if (!isAffirmative(trimmed)) { append("bot", answerForStep("crop_confirm")); return; }
      setClaimDraft({ ...draft, step: "incident" });
      append("bot", answerForStep("incident"));
      return;
    }
    if (draft.step === "incident") {
      const q = trimmed.toLocaleLowerCase();
      const options: [string, string[]][] = [
        ["Dry Spell / Deficit Rainfall", ["drought", "dry", "ಬರ", "ಮಳೆ ಕೊರತೆ"]],
        ["Unseasonal Rain / Hailstorm", ["rain", "hail", "ಅಕಾಲಿಕ ಮಳೆ", "ಆಲಿಕಲ್ಲು"]],
        ["Flood / Waterlogging", ["flood", "water", "ನೆರೆ", "ಪ್ರವಾಹ"]],
        ["Pest / Disease Outbreak", ["pest", "disease", "ಕೀಟ", "ರೋಗ"]],
      ];
      const incident = options.find(([, aliases]) => aliases.some((alias) => q.includes(alias)))?.[0];
      if (!incident) { append("bot", answerForStep("incident")); return; }
      setClaimDraft({ ...draft, incident_type: incident, step: "loss" });
      append("bot", `Incident recorded: ${incident}. ${answerForStep("loss")}`);
      return;
    }
    if (draft.step === "loss") {
      const rawAmount = trimmed.replace(/,/g, "").match(/[0-9]+(?:\.[0-9]+)?/);
      const amount = rawAmount ? Number(rawAmount[0]) : NaN;
      if (!Number.isFinite(amount) || amount < 0 || amount > 1000000000) { append("bot", "Please say a valid loss amount in rupees, such as 12000."); return; }
      setClaimDraft({ ...draft, estimated_loss_amount: amount, step: "location" });
      append("bot", `Estimated loss ₹${amount.toLocaleString("en-IN")}. ${answerForStep("location")}`);
      return;
    }
    if (draft.step === "location") {
      if (isNegative(trimmed)) {
        setClaimDraft({ ...draft, gps_location: null, step: "evidence" });
        append("bot", `I will leave GPS off. ${answerForStep("evidence")}`);
        return;
      }
      if (!isAffirmative(trimmed)) { append("bot", answerForStep("location")); return; }
      try {
        const gps = await getCurrentLocation();
        setClaimDraft({ ...draft, gps_location: gps, step: "evidence" });
        append("bot", `GPS location found (about ±${Math.round(gps.accuracy)} metres). ${answerForStep("evidence")}`);
      } catch {
        setClaimDraft({ ...draft, gps_location: null, step: "evidence" });
        append("bot", `I could not get GPS. You can continue without it. ${answerForStep("evidence")}`);
      }
      return;
    }
    if (draft.step === "evidence") {
      if (isNegative(trimmed)) {
        setClaimDraft({ ...draft, step: "confirm" });
        append("bot", claimSummary(draft));
        return;
      }
      if (!isAffirmative(trimmed) && !/camera|photo|ಫೋಟೋ|ಕ್ಯಾಮೆರಾ/i.test(trimmed)) { append("bot", answerForStep("evidence")); return; }
      setClaimDraft({ ...draft, step: "capture" });
      append("bot", answerForStep("capture"));
      window.setTimeout(() => dispatchUiAction({ type: "OPEN_CAMERA" }), 250);
      return;
    }
    if (draft.step === "capture") {
      if (isNegative(trimmed) || /skip|ಬೇಡ|ಬಿಟ್ಟು/i.test(trimmed)) {
        setClaimDraft({ ...draft, step: "confirm" });
        append("bot", `No photo attached. ${answerForStep("confirm")}`);
        return;
      }
      if (/countdown|ಕೌಂಟ್.?ಡೌನ್/i.test(trimmed)) {
        append("bot", language === "kn" ? "ಮೂರು... ಎರಡು... ಒಂದು... ಫೋಟೋ ತೆಗೆಯುತ್ತಿದ್ದೇನೆ." : "Three… two… one… capturing the photo.");
        window.setTimeout(() => dispatchUiAction({ type: "CAPTURE_PHOTO" }), 3000);
        return;
      }
      if (/capture|click|photo|tege|ತೆಗ|ಚಿತ್ರ/i.test(trimmed) || isAffirmative(trimmed)) {
        append("bot", language === "kn" ? "ಫೋಟೋ ತೆಗೆಯುತ್ತಿದ್ದೇನೆ." : "Capturing a field photo now.");
        dispatchUiAction({ type: "CAPTURE_PHOTO" });
        return;
      }
      append("bot", answerForStep("capture"));
      return;
    }
    if (draft.step === "confirm") {
      if (isNegative(trimmed)) { setClaimDraft(null); append("bot", "Claim submission cancelled. Your form values remain available for editing."); return; }
      if (!isAffirmative(trimmed)) { append("bot", answerForStep("confirm")); return; }
      setClaimDraft({ ...draft, step: "submitting" });
      append("bot", answerForStep("submitting"));
      dispatchUiAction({ type: "SUBMIT_CLAIM" });
    }
  };

  const sendPrompt = async (raw: string, spoken = false) => {
    const question = raw.trim();
    if (!question || sending) return;
    if (spoken) { voiceModeRef.current = true; setVoiceMode(true); }
    append("user", question); setInput(""); setError("");
    const draft = claimDraftRef.current;
    if (draft) {
      await handleClaimAnswer(question);
      if (spoken) {
        const lastBot = [...messagesRef.current].reverse().find((message) => message.sender === "bot");
        const capturing = draft.step === "capture" && (/capture|click|photo|tege|ತೆಗ|ಚಿತ್ರ|countdown/i.test(question) || isAffirmative(question));
        const submitting = draft.step === "confirm" && isAffirmative(question);
        if (lastBot) speak(lastBot.text, !capturing && !submitting);
      }
      return;
    }
    const fastAction = localAction(question);
    if (fastAction?.type === "START_CLAIM") {
      await startClaim();
      if (spoken) { const lastBot = [...messagesRef.current].reverse().find((message) => message.sender === "bot"); if (lastBot) speak(lastBot.text); }
      return;
    }
    if (fastAction) {
      dispatchUiAction(fastAction);
      const reply = fastAction.type === "NAVIGATE" ? `Opening ${fastAction.path.split("/").pop()}.` : "Okay, opening the camera action.";
      append("bot", reply);
      if (spoken) speak(reply);
      return;
    }
    setSending(true);
    try {
      const result = await apiRequest<AssistantReply>("/api/v1/assistant/query", { method: "POST", body: JSON.stringify({ question, language }) }, token || undefined);
      if (result.action) {
        if (result.action.type === "NAVIGATE" && result.action.intent === "start_claim") await startClaim();
        else dispatchUiAction(result.action);
      }
      const sources = result.sources.map((source) => `${source.title}: ${source.source}`).join("\n");
      const reply = `${result.answer}${sources ? `\n\n${t("chatSources")}:\n${sources}` : ""}${result.disclaimer ? `\n\n${result.disclaimer}` : ""}`;
      if (!result.action || result.action.type !== "NAVIGATE" || result.action.intent !== "start_claim") append("bot", reply);
      if (spoken) speak(reply);
    } catch {
      const reply = t("chatApiUnavailable"); append("bot", reply); if (spoken) speak(reply);
    } finally { setSending(false); }
  };

  const startListening = () => {
    setError("");
    const handle = speechAdapter.listen(voiceLanguage, {
      onTranscript: (transcript) => {
        if (!transcript) { setError(t("chatNoSpeech")); return; }
        setInput(transcript);
        void sendPrompt(transcript, voiceModeRef.current);
      },
      onError: () => { setListening(false); setError(t("chatSpeechError")); },
      onEnd: () => setListening(false),
    });
    if (!handle) { setError(t("chatSpeechUnsupported")); return; }
    recognitionRef.current = handle;
    setListening(true);
  };
  const speak = (text: string, resumeListening = true) => {
    setError("");
    if (muted) {
      setSpeaking(false);
      if (resumeListening && voiceModeRef.current) startListening();
      return;
    }
    setSpeaking(true);
    speechAdapter.speak(text, voiceLanguage, () => {
      setSpeaking(false);
      if (resumeListening && voiceModeRef.current) startListening();
    }, () => { setSpeaking(false); setError(t("chatSpeechPlayback")); });
  };
  const voiceCallbacksRef = useRef({ append, claimSummary, speak });
  useEffect(() => { voiceCallbacksRef.current = { append, claimSummary, speak }; });
  const stopListening = () => { recognitionRef.current?.stop(); recognitionRef.current = null; setListening(false); };
  const stopSpeaking = () => { speechAdapter.stopSpeaking(); setSpeaking(false); };
  const stopVoiceSession = () => { voiceModeRef.current = false; setVoiceMode(false); stopListening(); stopSpeaking(); };
  const toggleMute = () => {
    const nextMuted = !muted;
    setMuted(nextMuted);
    stopSpeaking();
    if (nextMuted && voiceModeRef.current) startListening();
  };
  const startVoiceSession = () => {
    setIsOpen(true); setIsMinimized(false); setError("");
    voiceModeRef.current = true; setVoiceMode(true);
    const name = user?.full_name?.trim() || (language === "kn" ? "ರೈತರೆ" : "farmer");
    const greeting = user?.preferred_language === "kn"
      ? `ನಮಸ್ಕಾರ ${name}, ನಾನು ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?`
      : `Hello ${name}, how can I help you?`;
    window.setTimeout(() => speak(greeting), 100);
  };
  const reset = () => {
    setClaimDraft(null);
    const initial = [{ id: nextId(), sender: "bot" as const, text: t("assistantGreeting") }];
    messagesRef.current = initial; setMessages(initial);
    setInput(""); setError(""); stopVoiceSession();
  };

  useEffect(() => {
    const onPhotoCaptured = (event: Event) => {
      const draft = claimDraftRef.current;
      if (!draft || draft.step !== "capture") return;
      const detail = (event as CustomEvent<{ fileName?: string; location?: string | null }>).detail;
      const summary = voiceCallbacksRef.current.claimSummary({ ...draft, gps_location: detail?.location ? draft.gps_location : null }, detail?.fileName);
      setClaimDraft({ ...draft, step: "confirm" });
      voiceCallbacksRef.current.append("bot", summary);
      if (voiceModeRef.current) voiceCallbacksRef.current.speak(summary);
    };
    const onClaimSubmitted = (event: Event) => {
      const draft = claimDraftRef.current;
      if (!draft || draft.step !== "submitting") return;
      const result = (event as CustomEvent<{ claimNumber?: string; photoUploadFailures?: number }>).detail;
      const summary = `${language === "kn" ? "ಕ್ಲೈಮ್ ಯಶಸ್ವಿಯಾಗಿ ಸಲ್ಲಿಸಲಾಗಿದೆ" : "Claim submitted successfully"}${result?.claimNumber ? `. Reference ${result.claimNumber}` : ""}${result?.photoUploadFailures ? `. ${result.photoUploadFailures} photo upload(s) need attention in the form.` : ""}.`;
      setClaimDraft(null); voiceCallbacksRef.current.append("bot", summary);
      if (voiceModeRef.current) voiceCallbacksRef.current.speak(summary);
    };
    const onClaimFailed = (event: Event) => {
      if (claimDraftRef.current?.step !== "submitting") return;
      const message = (event as CustomEvent<{ message?: string }>).detail?.message || "Claim submission failed. Review the form and try again.";
      setClaimDraft((draft) => draft ? { ...draft, step: "confirm" } : draft);
      voiceCallbacksRef.current.append("bot", message);
      if (voiceModeRef.current) voiceCallbacksRef.current.speak(message);
    };
    window.addEventListener("kig-voice-photo-captured", onPhotoCaptured);
    window.addEventListener("kig-claim-submitted", onClaimSubmitted);
    window.addEventListener("kig-claim-submit-failed", onClaimFailed);
    return () => {
      window.removeEventListener("kig-voice-photo-captured", onPhotoCaptured);
      window.removeEventListener("kig-claim-submitted", onClaimSubmitted);
      window.removeEventListener("kig-claim-submit-failed", onClaimFailed);
    };
  }, [language]);
  useEffect(() => { messageEndRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, sending]);
  useEffect(() => () => { voiceModeRef.current = false; recognitionRef.current?.stop(); speechAdapter.stopSpeaking(); }, []);
  const handleSubmit = (event: FormEvent) => { event.preventDefault(); void sendPrompt(input); };

  if (!isOpen) return <button type="button" className="kig-chat-fab" onClick={startVoiceSession} aria-label="Talk to KIG voice assistant"><Mic size={23} /><span>Talk to KIG</span></button>;

  return <section className={`kig-chat-drawer${isMinimized ? " is-minimized" : ""}`} aria-label="KIG agricultural assistant" aria-live="polite">
    <header className="kig-chat-header"><div className="kig-chat-brand"><span><SproutIcon /></span><div><strong>KIG Assistant</strong><small>{languages.find(([code]) => code === language)?.[1]} · Insurance · Mandi · Schemes</small></div></div><div className="kig-chat-actions"><button type="button" className={listening ? "active" : ""} onClick={voiceMode ? stopVoiceSession : startVoiceSession} aria-label={voiceMode ? "Stop voice session" : "Start voice session"} title={voiceMode ? "Stop voice session" : "Start voice session"}>{voiceMode ? <Square size={15} /> : <Mic size={15} />}</button><button type="button" onClick={toggleMute} aria-label={muted ? "Unmute voice" : "Mute voice"} title={muted ? "Unmute voice" : "Mute voice"}>{muted ? <VolumeX size={15} /> : <Volume2 size={15} />}</button><button type="button" onClick={reset} aria-label="Reset conversation" title="Reset"><RotateCcw size={15} /></button><button type="button" onClick={() => setIsMinimized((value) => !value)} aria-label={isMinimized ? "Expand" : "Minimize"} title={isMinimized ? "Expand" : "Minimize"}><Minus size={15} /></button><button type="button" onClick={() => { stopVoiceSession(); setIsOpen(false); }} aria-label="Close assistant" title="Close"><X size={16} /></button></div></header>
    {!isMinimized && <><div className={`kig-voice-status ${speaking ? "speaking" : listening ? "listening" : ""}`} aria-live="polite">{speaking ? "Speaking" : listening ? "Listening for your reply…" : voiceMode ? "Voice session ready" : "Chat assistant"}</div><div className="kig-chat-messages">{messages.map((message) => <div key={message.id} className={`kig-msg kig-msg-${message.sender}`}><span>{message.text}</span>{message.sender === "bot" && message.id !== "welcome" && <button type="button" className="kig-msg-speak" onClick={() => speak(message.text)} aria-label="Read this answer aloud"><Volume2 size={14} /></button>}</div>)}{claimDraft && <div className="kig-claim-progress"><strong>Claim application · {claimDraft.step === "confirm" ? t("reviewClaim") : "In progress"}</strong><span className={claimDraft.crop_id ? "done" : ""}>Crop {claimDraft.crop_id ? "✓" : "…"}</span><span className={claimDraft.incident_type ? "done" : ""}>Loss type {claimDraft.incident_type ? "✓" : "…"}</span><span className={["loss", "confirm"].includes(claimDraft.step) ? "done" : ""}>Description {["loss", "confirm"].includes(claimDraft.step) ? "✓" : "…"}</span><span className={claimDraft.step === "confirm" ? "done" : ""}>Estimated loss {claimDraft.step === "confirm" ? "✓" : "…"}</span>{claimDraft.step === "confirm" && <div className="kig-claim-actions"><button type="button" disabled={sending} onClick={() => void handleClaimAnswer("submit")}>{t("submitClaim")}</button><button type="button" onClick={() => navigate("/farmer/insurance")}>{localized("reviewForm", "Review form")}</button><button type="button" onClick={() => { append("bot", localized("claimEditPrompt", "Type edit crop, edit loss type, edit description, or edit amount to change a field.")); }}>{localized("edit", "Edit")}</button><button type="button" className="secondary" disabled={sending} onClick={() => void handleClaimAnswer("cancel")}>{t("cancel")}</button></div>}</div>}<div ref={messageEndRef} /></div>
      <div className="kig-chat-suggestions">{["What is my claim status?", "Today's ragi mandi price", "Which schemes match my profile?", "Help me submit a claim"].map((prompt) => <button type="button" key={prompt} onClick={() => void sendPrompt(prompt)} disabled={sending}>{prompt}</button>)}</div>
      {error && <div className="kig-chat-error" role="alert">{error}</div>}
      {sending && <div className="kig-chat-loading"><span /> KIG is checking your information…</div>}
      <form className="kig-chat-form" onSubmit={handleSubmit}><button type="button" onClick={listening ? stopListening : startListening} aria-label={listening ? "Stop listening" : "Speak a question"} className={listening ? "active" : ""}>{listening ? <Square size={17} /> : <Mic size={18} />}</button><input value={input} onChange={(event) => setInput(event.target.value)} placeholder={listening ? "Listening…" : t("typeQuestion")} aria-label={t("typeQuestion")} /><button type="submit" aria-label={t("send")} disabled={sending || !input.trim()}><Send size={17} /></button></form>
      <div className="kig-chat-footer"><span>Check answers and claim details before acting.</span>{speaking && <button type="button" onClick={stopSpeaking}><Square size={13} /> {t("stop")}</button>}</div></>}
  </section>;
}

function SproutIcon() { return <MessageSquare size={17} />; }
