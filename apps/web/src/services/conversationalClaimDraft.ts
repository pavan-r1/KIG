export type ConversationalClaimPrefill = {
  crop_id?: number;
  crop_name?: string;
  incident_type?: string;
  incident_description?: string;
  area_acres?: number;
  estimated_loss_amount?: number | null;
  policy_number?: string;
  gps_location?: { latitude: number; longitude: number; accuracy: number; timestamp: number } | null;
  voice_action?: "OPEN_CAMERA" | "CAPTURE_PHOTO" | "SUBMIT_CLAIM";
  step: string;
};

export function publishConversationalClaimDraft(userId: number | string, draft: ConversationalClaimPrefill | null) {
  const key = `kig-conversational-claim-${userId}`;
  if (draft) sessionStorage.setItem(key, JSON.stringify(draft));
  else sessionStorage.removeItem(key);
  window.dispatchEvent(new CustomEvent("kig-conversational-claim", { detail: { userId: String(userId), draft } }));
}

export function readConversationalClaimDraft(userId: number | string): ConversationalClaimPrefill | null {
  try {
    const stored = sessionStorage.getItem(`kig-conversational-claim-${userId}`);
    return stored ? JSON.parse(stored) as ConversationalClaimPrefill : null;
  } catch { return null; }
}
