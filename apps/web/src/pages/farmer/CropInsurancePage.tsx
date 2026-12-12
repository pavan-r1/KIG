import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import {
  Camera,
  CheckCircle2,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  History,
  MapPin,
  PlusCircle,
  Printer,
  RotateCcw,
  Search,
  ShieldCheck,
  Video,
  X,
} from "lucide-react";
import DashboardLayout from "../../components/DashboardLayout";
import { Link } from "react-router-dom";
import { useLanguage } from "../../i18n";
import { readConversationalClaimDraft } from "../../services/conversationalClaimDraft";
import { getCurrentLocation, type FarmerLocation } from "../../services/location";
import { useAuth } from "../../context/useAuth";
import "./CropInsurance.css";

type RegisteredDoc = {
  id: string;
  label: string;
  referenceCode: string;
  fetchedFrom: string;
};

type GeoPhotoItem = {
  id: string;
  fileName: string;
  sizeKb: number;
  previewUrl: string;
  blob?: Blob;
  coords: string | null;
  capturedAt: string;
  source: "Live Camera" | "Auto GPS" | "Registered Location";
  gpsLocation?: FarmerLocation | null;
};

type FarmerCropOption = {
  id: number;
  label: string;
  cropName: string;
  areaAcres: number;
  landId?: number;
};

type ClaimRecord = {
  id: string;
  claimNumber?: string;
  cropName: string;
  season: string;
  incidentType: string;
  areaAcres: number;
  estimatedLoss: number | null;
  status: "Submitted" | "Under Review" | "Approved" | "Action Required";
  submittedDate: string;
  geoTag?: string;
  photoCount?: number;
  evidencePhotos?: GeoPhotoItem[];
  attachedDocRecords?: RegisteredDoc[];
  autoFetchedDocs?: string[];
  officerNote?: string;
};

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_URL ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

async function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        resolve(reader.result);
      } else {
        reject(new Error("Could not read the field evidence photo."));
      }
    };
    reader.onerror = () =>
      reject(reader.error ?? new Error("Could not read the field evidence photo."));
    reader.readAsDataURL(blob);
  });
}

async function loadClaimEvidence(
  claimId: string,
  token: string,
  geoTag?: string
): Promise<GeoPhotoItem[]> {
  const headers = { Authorization: `Bearer ${token}` };
  const documentsResponse = await fetch(
    `${API_BASE}/api/v1/insurance/claims/${claimId}/documents`,
    { headers }
  );
  if (!documentsResponse.ok) {
    throw new Error(`Could not load claim documents (${documentsResponse.status}).`);
  }

  const payload = (await documentsResponse.json()) as {
    documents?: Array<Record<string, unknown>>;
  };
  const evidenceDocuments = (payload.documents ?? []).filter(
    (document) => document.document_type === "field_evidence"
  );

  return Promise.all(
    evidenceDocuments.map(async (document) => {
      if (document.id == null) {
        throw new Error("A field evidence document is missing its ID.");
      }

      const response = await fetch(
        `${API_BASE}/api/v1/insurance/claims/${claimId}/documents/${document.id}/download`,
        { headers }
      );
      if (!response.ok) {
        throw new Error(`Could not download field evidence (${response.status}).`);
      }

      const blob = await response.blob();
      const uploadedAt = String(document.uploaded_at ?? "");
      const uploadedDate = new Date(uploadedAt);

      return {
        id: String(document.id),
        fileName: String(document.original_filename ?? "field-evidence.jpg"),
        sizeKb: Math.max(1, Math.round(blob.size / 1024)),
        previewUrl: await blobToDataUrl(blob),
        coords: geoTag ?? null,
        capturedAt: Number.isNaN(uploadedDate.getTime())
          ? uploadedAt
          : uploadedDate.toLocaleString("en-IN"),
        source: "Live Camera" as const,
      };
    })
  );
}

function parseNumberLoose(val: unknown, fallback = 0): number {
  if (typeof val === "number" && Number.isFinite(val)) return val;
  if (typeof val === "string") {
    const cleaned = val.replace(/[^0-9.-]/g, "");
    const num = Number(cleaned);
    if (Number.isFinite(num) && cleaned !== "") return num;
  }
  return fallback;
}

function formatPlaceParts(record: Record<string, unknown>): string {
  const parts = [
    record.village,
    record.taluk,
    record.district,
    record.state,
  ]
    .map((p) => (typeof p === "string" ? p.trim() : ""))
    .filter(Boolean);
  return Array.from(new Set(parts)).join(", ");
}

function buildMapsUrl(geoTag?: string): string | null {
  if (!geoTag) return null;
  const coordMatch = geoTag.match(/(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/);
  if (coordMatch) {
    return `https://www.google.com/maps?q=${coordMatch[1]},${coordMatch[2]}`;
  }
  const cleanQuery = geoTag.replace(/^Registered Location:\s*/i, "").trim();
  if (!cleanQuery) return null;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(cleanQuery)}`;
}

function extractGeoFromDescription(desc: unknown): string | undefined {
  if (typeof desc !== "string") return undefined;
  const match = desc.match(/(?:GPS|Location)\s*:\s*(.+)$/i);
  return match ? match[1].trim() : undefined;
}

function formatStatusLabel(rawStatus: unknown): ClaimRecord["status"] {
  const normalized = String(rawStatus || "submitted").toLowerCase();
  if (normalized === "approved") return "Approved";
  if (normalized === "under_review" || normalized === "under review") {
    return "Under Review";
  }
  if (
    normalized === "action_required" ||
    normalized === "action required" ||
    normalized === "rejected"
  ) {
    return "Action Required";
  }
  return "Submitted";
}

function normalizeClaims(
  payload: unknown,
  cropNameById: Record<number, string> = {}
): ClaimRecord[] {
  const list = Array.isArray(payload)
    ? payload
    : payload &&
        typeof payload === "object" &&
        Array.isArray((payload as { claims?: unknown }).claims)
      ? (payload as { claims: unknown[] }).claims
      : [];

  return list
    .filter(
      (item): item is Record<string, unknown> =>
        Boolean(item && typeof item === "object")
    )
    .map((item, idx) => {
      const status = formatStatusLabel(item.status);
      const cropId = parseNumberLoose(item.crop_id ?? item.cropId, 0);
      const resolvedCropName = String(
        item.crop_name ??
          item.cropName ??
          (cropId && cropNameById[cropId] ? cropNameById[cropId] : "") ??
          item.crop ??
          item.commodity ??
          "Crop name unavailable"
      );

      const rawLoss = item.estimated_loss_amount ??
          item.estimated_loss ??
          item.estimatedLoss ??
          item.loss_amount ??
          item.claimed_amount ??
          item.damage_amount ??
          item.amount;
      const lossVal = rawLoss === null || rawLoss === undefined ? null : parseNumberLoose(rawLoss, 0);

      const areaVal = parseNumberLoose(
        item.area_acres ??
          item.areaAcres ??
          item.cultivated_area_acres ??
          item.affected_area_acres,
        0
      );

      const photoVal = parseNumberLoose(
        item.photo_count ?? item.photoCount ?? item.evidence_count,
        0
      );

      const rawDate = String(
        item.submitted_date ??
          item.submittedDate ??
          item.submitted_at ??
          item.created_at ??
          new Date().toISOString()
      );

      const parsedGeo =
        typeof (item.geo_tag ?? item.geoTag) === "string"
          ? String(item.geo_tag ?? item.geoTag)
          : extractGeoFromDescription(item.incident_description) ||
            undefined;

      return {
        id: String(item.id ?? item.claim_id ?? `CLM-${idx + 1}`),
        claimNumber:
          typeof item.claim_number === "string" ? item.claim_number : undefined,
        cropName: resolvedCropName,
        season: String(item.season ?? item.crop_season ?? /season:\s*([^;]+)/i.exec(String(item.incident_description ?? ""))?.[1] ?? "Season not recorded"),
        incidentType: String(
          item.incident_type ??
            item.incidentType ??
            item.loss_type ??
            item.reason ??
            "Crop Loss"
        ),
        areaAcres: areaVal > 0 ? areaVal : 0,
        estimatedLoss: lossVal,
        status,
        submittedDate: rawDate.slice(0, 10),
        geoTag: parsedGeo,
        photoCount: photoVal,
        attachedDocRecords: [],
        autoFetchedDocs: [],
        officerNote:
          typeof (
            item.officer_note ??
            item.officerNote ??
            item.remarks
          ) === "string"
            ? String(
                item.officer_note ??
                  item.officerNote ??
                  item.remarks
              )
            : undefined,
      };
    });
}

function escapeCsvCell(value: unknown): string {
  const str = String(value ?? "");
  const escaped = str.replace(/"/g, '""');
  return `"${escaped}"`;
}

export default function CropInsurancePage() {
  const { token, user } = useAuth();
  const { t } = useLanguage();
  const idCounterRef = useRef(1);

  const nextId = useCallback((prefix: string) => {
    idCounterRef.current += 1;
    return `${prefix}-${idCounterRef.current}`;
  }, []);

  const [claims, setClaims] = useState<ClaimRecord[]>([]);
  const [registeredDocs, setRegisteredDocs] = useState<RegisteredDoc[]>([]);
  const [cropOptions, setCropOptions] = useState<FarmerCropOption[]>([]);
  const [selectedCropId, setSelectedCropId] = useState<string>("");
  const [policyNumber, setPolicyNumber] = useState<string>("");
  const [insuranceProvider, setInsuranceProvider] = useState<string>("");

  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [historySearch, setHistorySearch] = useState<string>("");
  const [sortBy, setSortBy] = useState<"recent" | "loss-desc" | "loss-asc">(
    "recent"
  );
  const [selectedClaim, setSelectedClaim] = useState<ClaimRecord | null>(null);

  const [fetchedToken, setFetchedToken] = useState<string | null>(null);
  const loading = Boolean(token) && fetchedToken !== token;
  const [bannerMsg, setBannerMsg] = useState("");

  const [cropName, setCropName] = useState("");
  const [season, setSeason] = useState(() => {
    const year = new Date().getFullYear();
    return new Date().getMonth() >= 5 && new Date().getMonth() <= 9 ? `Kharif ${year}` : `Rabi ${year}-${year + 1}`;
  });
  const [incidentType, setIncidentType] = useState("");
  const [incidentDescription, setIncidentDescription] = useState("");
  const [areaAcres, setAreaAcres] = useState("");
  const [estimatedLoss, setEstimatedLoss] = useState("");

  // Location-aware GPS + registered land/profile location state
  const [liveGpsTag, setLiveGpsTag] = useState<string>("");
  const [gpsLocation, setGpsLocation] = useState<FarmerLocation | null>(null);
  const [allowUploadGps, setAllowUploadGps] = useState(false);
  const [resolvedPlaceName, setResolvedPlaceName] = useState<string>("");
  const [registeredLocationTag, setRegisteredLocationTag] =
    useState<string>("");
  const [landLocationById, setLandLocationById] = useState<
    Record<number, string>
  >({});
  const [gpsStatus, setGpsStatus] = useState<
    "locked" | "fallback" | "unavailable"
  >(navigator.geolocation ? "fallback" : "unavailable");

  useEffect(() => {
    if (!user?.id) return;
    const applyDraft = (draft: ReturnType<typeof readConversationalClaimDraft> | null) => {
      if (!draft) return;
      setBannerMsg("Conversational draft loaded into this form. Review the details before submitting.");
      if (draft.crop_id && cropOptions.some((crop) => crop.id === draft.crop_id)) {
        setSelectedCropId(String(draft.crop_id));
        const crop = cropOptions.find((item) => item.id === draft.crop_id);
        if (crop) { setCropName(crop.cropName); setAreaAcres(String(crop.areaAcres)); }
      }
      if (draft.incident_type) setIncidentType(draft.incident_type);
      if (draft.incident_description !== undefined) setIncidentDescription(draft.incident_description || "");
      if (draft.estimated_loss_amount !== undefined) setEstimatedLoss(draft.estimated_loss_amount === null ? "" : String(draft.estimated_loss_amount));
      if (draft.area_acres !== undefined) setAreaAcres(String(draft.area_acres));
      if (draft.policy_number !== undefined) setPolicyNumber(draft.policy_number);
      if (draft.gps_location) {
        setGpsLocation(draft.gps_location);
        setResolvedPlaceName("");
        setLiveGpsTag(`${draft.gps_location.latitude.toFixed(6)}, ${draft.gps_location.longitude.toFixed(6)} (±${Math.round(draft.gps_location.accuracy)}m)`);
        setGpsStatus("locked");
        setAllowUploadGps(true);
      }
    };
    applyDraft(readConversationalClaimDraft(user.id));
    const onDraft = (event: Event) => {
      const detail = (event as CustomEvent<{ userId: string; draft: ReturnType<typeof readConversationalClaimDraft> | null }>).detail;
      if (detail?.userId === String(user.id)) applyDraft(detail.draft);
    };
    window.addEventListener("kig-conversational-claim", onDraft);
    return () => window.removeEventListener("kig-conversational-claim", onDraft);
  }, [cropOptions, user?.id]);

  const activeLocationGeoTag = useMemo(() => {
    if (liveGpsTag) {
      return resolvedPlaceName
        ? `${resolvedPlaceName} · ${liveGpsTag}`
        : liveGpsTag;
    }
    return registeredLocationTag;
  }, [liveGpsTag, resolvedPlaceName, registeredLocationTag]);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraStarting, setCameraStarting] = useState(false);

  const [photos, setPhotos] = useState<GeoPhotoItem[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const claimFormRef = useRef<HTMLFormElement | null>(null);

  const refreshGps = async () => {
    try {
      const location = await getCurrentLocation();
      setGpsLocation(location);
      setResolvedPlaceName("");
      setLiveGpsTag(`${location.latitude.toFixed(6)}, ${location.longitude.toFixed(6)} (±${Math.round(location.accuracy)}m)`);
      setGpsStatus("locked");
    } catch {
      setGpsLocation(null);
      setLiveGpsTag("");
      setGpsStatus("fallback");
    }
  };

  useEffect(() => {
    let active = true;
    if (!token) return;

    const headers = { Authorization: `Bearer ${token}` };

    Promise.allSettled([
      fetch(`${API_BASE}/api/v1/insurance/claims`, { headers }).then((r) =>
        r.ok ? r.json() : null
      ),
      fetch(`${API_BASE}/api/v1/farmer/profile`, { headers }).then((r) =>
        r.ok ? r.json() : null
      ),
      fetch(`${API_BASE}/api/v1/farmer/lands`, { headers }).then((r) =>
        r.ok ? r.json() : null
      ),
      fetch(`${API_BASE}/api/v1/farmer/crops`, { headers }).then((r) =>
        r.ok ? r.json() : null
      ),
    ])
      .then(async ([claimsRes, profileRes, landsRes, cropsRes]) => {
        if (!active) return;

        let profilePlace = "";
        const fetchedDocs: RegisteredDoc[] = [];

        if (profileRes.status === "fulfilled" && profileRes.value) {
          const prof = profileRes.value as Record<string, unknown>;
          profilePlace = formatPlaceParts(prof);

        }

        const landPlaceMap: Record<number, string> = {};
        let firstLandTag = "";
        if (
          landsRes.status === "fulfilled" &&
          Array.isArray(landsRes.value) &&
          landsRes.value.length > 0
        ) {
          landsRes.value.forEach((rawLand, idx) => {
            if (!rawLand || typeof rawLand !== "object") return;
            const land = rawLand as Record<string, unknown>;
            const landId = parseNumberLoose(land.id, idx + 1);
            const surveyNo =
              land.survey_number ?? land.rtc_number ?? land.id;
            const place = formatPlaceParts(land) || profilePlace;
            const tag = [
              surveyNo ? `Sy. No. ${String(surveyNo)}` : "",
              place,
            ]
              .filter(Boolean)
              .join(" · ");
            if (tag) {
              landPlaceMap[landId] = tag;
              if (!firstLandTag) firstLandTag = tag;
            }
          });

          const firstLand = landsRes.value[0] as Record<string, unknown>;
          const surveyNo =
            firstLand.survey_number ?? firstLand.rtc_number ?? firstLand.id;
          fetchedDocs.push({
            id: "doc-land-rtc",
            label: `KIG land details · ${landsRes.value.length} parcel(s)`,
            referenceCode: surveyNo ? `Survey ${String(surveyNo)}` : "Registered in KIG",
            fetchedFrom: "Saved farmer land records",
          });
        }

        setLandLocationById(landPlaceMap);

        const cropMap: Record<number, string> = {};
        let selectedCropLandTag = "";
        if (cropsRes.status === "fulfilled" && Array.isArray(cropsRes.value)) {
          const parsedCrops: FarmerCropOption[] = cropsRes.value
            .filter(
              (c): c is Record<string, unknown> =>
                Boolean(c && typeof c === "object")
            )
            .map((c, idx) => {
              const id = parseNumberLoose(c.id, idx + 1);
              const landId = parseNumberLoose(c.land_id, 0);
              const name = String(c.crop_name ?? c.name ?? `Crop #${id}`);
              const acres = parseNumberLoose(
                c.cultivated_area_acres ?? c.area_acres,
                1
              );
              cropMap[id] = name;
              return {
                id,
                landId: landId || undefined,
                cropName: name,
                areaAcres: acres > 0 ? acres : 1,
                label: `${name} (ID #${id}, ${acres > 0 ? acres : 1} ac)`,
              };
            });

          setCropOptions(parsedCrops);
          if (parsedCrops.length) fetchedDocs.push({ id: "registered-crops", label: `KIG crop details · ${parsedCrops.length} crop record(s)`, referenceCode: "Registered in KIG", fetchedFrom: "Saved farmer crop records" });
          if (parsedCrops.length > 0) {
            fetchedDocs.push({ id: "registered-crops", label: `KIG crop details · ${parsedCrops.length} crop record(s)`, referenceCode: "Registered in KIG", fetchedFrom: "Saved farmer crop records" });
          }
          if (parsedCrops.length > 0) {
            const firstCrop = parsedCrops[0];
            setSelectedCropId(String(firstCrop.id));
            setCropName(firstCrop.cropName);
            setAreaAcres(String(firstCrop.areaAcres));
            if (firstCrop.landId && landPlaceMap[firstCrop.landId]) {
              selectedCropLandTag = landPlaceMap[firstCrop.landId];
            }
          }
        }

        const fallbackLocation =
          selectedCropLandTag || firstLandTag || profilePlace;
        if (fallbackLocation) {
          setRegisteredLocationTag(fallbackLocation);
        }

        if (claimsRes.status === "fulfilled" && claimsRes.value) {
          const parsed = normalizeClaims(claimsRes.value, cropMap);
          if (parsed.length > 0) {
            const claimsWithEvidence = await Promise.all(
              parsed.map(async (claim) => {
                if (!/^\d+$/.test(claim.id)) return claim;
                try {
                  const evidencePhotos = await loadClaimEvidence(
                    claim.id,
                    token,
                    claim.geoTag
                  );
                  return {
                    ...claim,
                    photoCount: evidencePhotos.length,
                    evidencePhotos,
                  };
                } catch (error) {
                  if (active) {
                    setBannerMsg(
                      `Could not load evidence for claim ${claim.claimNumber || claim.id}: ${
                        error instanceof Error ? error.message : String(error)
                      }`
                    );
                  }
                  return claim;
                }
              })
            );
            if (active) setClaims(claimsWithEvidence);
          }
        }

        setRegisteredDocs(fetchedDocs);
      })
      .finally(() => {
        if (active) setFetchedToken(token);
      });

    return () => {
      active = false;
    };
  }, [token]);

  useEffect(() => {
    if (!cameraOpen || !streamRef.current || !videoRef.current) return;
    videoRef.current.srcObject = streamRef.current;
    videoRef.current.play().catch(() => {});
  }, [cameraOpen]);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (!selectedClaim) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSelectedClaim(null);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [selectedClaim]);

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOpen(false);
  }, []);

  const startCamera = useCallback(async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setBannerMsg(
        "Live camera API is not available in this browser or context."
      );
      return;
    }

    setCameraStarting(true);
    setBannerMsg("");

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOpen(true);
    } catch {
      setBannerMsg(
        "Camera permission was denied or no camera device was found."
      );
    } finally {
      setCameraStarting(false);
    }
  }, []);

  const capturePhotoFromCamera = useCallback(() => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) {
      setBannerMsg("Camera frame not ready yet—wait a moment and click Capture.");
      return;
    }

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.88);
    const photoId = nextId("cam-photo");
    const fileName = `field-capture-${photoId}.jpg`;
    const nowLabel = new Date().toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
    const activeGeo = activeLocationGeoTag.trim() || null;

    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setBannerMsg("Could not capture the field evidence photo.");
          return;
        }
        const approxKb = Math.max(1, Math.round(blob.size / 1024));

        const newPhoto: GeoPhotoItem = {
          id: photoId,
          fileName,
          sizeKb: approxKb,
          previewUrl: dataUrl,
          blob,
          coords: activeGeo,
          capturedAt: nowLabel,
          gpsLocation,
          source: liveGpsTag
            ? "Auto GPS"
            : activeGeo
              ? "Registered Location"
              : "Live Camera",
        };

        setPhotos((prev) => [newPhoto, ...prev]);
        stopCamera();
        window.dispatchEvent(new CustomEvent("kig-voice-photo-captured", { detail: { fileName, location: activeGeo } }));
        setBannerMsg(
          activeGeo
            ? `Captured ${fileName} tagged with location: ${activeGeo}.`
            : `Captured ${fileName}. Detecting location...`
        );
      },
      "image/jpeg",
      0.88
    );
  }, [activeLocationGeoTag, gpsLocation, liveGpsTag, nextId, stopCamera]);

  const removePhoto = (id: string) => {
    setPhotos((prev) => prev.filter((p) => p.id !== id));
  };

  const filteredClaims = useMemo(() => {
    const q = historySearch.trim().toLowerCase();
    const list = claims.filter((c) => {
      const matchesStatus = statusFilter === "all" || c.status === statusFilter;
      const matchesQuery =
        !q ||
        c.id.toLowerCase().includes(q) ||
        (c.claimNumber && c.claimNumber.toLowerCase().includes(q)) ||
        c.cropName.toLowerCase().includes(q) ||
        c.season.toLowerCase().includes(q) ||
        c.incidentType.toLowerCase().includes(q) ||
        (c.geoTag && c.geoTag.toLowerCase().includes(q));
      return matchesStatus && matchesQuery;
    });

    if (sortBy === "loss-desc") {
      return [...list].sort((a, b) => (b.estimatedLoss ?? 0) - (a.estimatedLoss ?? 0));
    }
    if (sortBy === "loss-asc") {
      return [...list].sort((a, b) => (a.estimatedLoss ?? 0) - (b.estimatedLoss ?? 0));
    }
    return list;
  }, [claims, historySearch, sortBy, statusFilter]);

  const totalEstimatedLoss = useMemo(
    () =>
      filteredClaims.reduce(
        (sum, c) =>
          sum + (typeof c.estimatedLoss === "number" && Number.isFinite(c.estimatedLoss) ? c.estimatedLoss : 0),
        0
      ),
    [filteredClaims]
  );

  const handleExportCsv = () => {
    const headers = [
      "Claim ID",
      "Claim Number",
      "Crop",
      "Season",
      "Incident Type",
      "Area (Acres)",
      "Estimated Loss (INR)",
      "Status",
      "Filed Date",
      "Location Geo Tag",
      "Photos Attached",
      "Officer Note",
    ];
    const rows = filteredClaims.map((c) => [
      escapeCsvCell(c.id),
      escapeCsvCell(c.claimNumber || ""),
      escapeCsvCell(c.cropName),
      escapeCsvCell(c.season),
      escapeCsvCell(c.incidentType),
      escapeCsvCell(c.areaAcres),
      escapeCsvCell(c.estimatedLoss),
      escapeCsvCell(c.status),
      escapeCsvCell(c.submittedDate),
      escapeCsvCell(c.geoTag || ""),
      escapeCsvCell(c.photoCount ?? 0),
      escapeCsvCell(c.officerNote || ""),
    ]);

    const csv = [
      headers.map(escapeCsvCell).join(","),
      ...rows.map((r) => r.join(",")),
    ].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "kig-crop-insurance-claims.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  const handleCreateClaim = async (e: FormEvent) => {
    e.preventDefault();
    const reportFailure = (message: string) => {
      setBannerMsg(message);
      window.dispatchEvent(new CustomEvent("kig-claim-submit-failed", { detail: { message } }));
    };
    const parsedArea = Number(areaAcres);
    const parsedLoss = estimatedLoss.trim() ? Number(estimatedLoss) : null;
    const resolvedGeo =
      photos.find((p) => p.coords)?.coords ||
      activeLocationGeoTag.trim() ||
      undefined;
    const capturedPhotosSnapshot = [...photos];
    const resolvedCropId =
      Number(selectedCropId) || 0;

    if (!resolvedCropId) { reportFailure("Add a registered crop before submitting this claim."); return; }
    if (!incidentType.trim()) { reportFailure("Select the crop loss type before submitting."); return; }
    if (!Number.isFinite(parsedArea) || parsedArea <= 0) { reportFailure("Enter the affected area in acres."); return; }
    if (parsedLoss !== null && (!Number.isFinite(parsedLoss) || parsedLoss < 0)) { reportFailure("Enter a valid estimated loss amount or leave it blank."); return; }
    setSubmitting(true);
    setBannerMsg("");

    const payload = {
      crop_id: resolvedCropId,
      policy_number: policyNumber.trim() || null,
      insurance_provider: insuranceProvider.trim() || null,
      incident_type: incidentType.trim(),
      incident_description: [
        incidentDescription.trim() || null,
        `Season: ${season}; affected area: ${parsedArea} acres.`,
        resolvedGeo ? `Location: ${resolvedGeo}` : null,
      ].filter(Boolean).join(" "),
      estimated_loss_amount: parsedLoss,
    };

    try {
      if (token) {
        const res = await fetch(`${API_BASE}/api/v1/insurance/claims`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify(payload),
        });

        if (!res.ok) {
          const errData = await res.json().catch(() => null);
          const detail =
            errData && typeof errData.detail === "string"
              ? errData.detail
              : `Server returned ${res.status}`;
          reportFailure(`Could not save claim to database: ${detail}`);
          return;
        }

        const created = (await res.json()) as Record<string, unknown>;
        const claimId =
          created.id === undefined || created.id === null
            ? ""
            : String(created.id);
        const uploadResults = await Promise.allSettled(
          capturedPhotosSnapshot.map(async (photo) => {
            if (!claimId || !photo.blob) {
              throw new Error("The claim ID or captured photo data is missing.");
            }
            const formData = new FormData();
            formData.append("document_type", "field_evidence");
            formData.append("file", photo.blob, photo.fileName);
            if (allowUploadGps && photo.gpsLocation) {
              formData.append("upload_latitude", String(photo.gpsLocation.latitude));
              formData.append("upload_longitude", String(photo.gpsLocation.longitude));
              formData.append("upload_gps_accuracy_meters", String(photo.gpsLocation.accuracy));
              formData.append("upload_location_captured_at", new Date(photo.gpsLocation.timestamp).toISOString());
              formData.append("upload_location_source", "device_gps");
              formData.append("upload_location_consent", "true");
            }
            const uploadResponse = await fetch(
              `${API_BASE}/api/v1/insurance/claims/${claimId}/documents`,
              {
                method: "POST",
                headers: { Authorization: `Bearer ${token}` },
                body: formData,
              }
            );
            if (!uploadResponse.ok) {
              const uploadError = (await uploadResponse.json().catch(() => null)) as
                | { detail?: unknown }
                | null;
              throw new Error(
                typeof uploadError?.detail === "string"
                  ? uploadError.detail
                  : `Server returned ${uploadResponse.status}`
              );
            }
          })
        );
        const persistedPhotos = capturedPhotosSnapshot.filter(
          (_, index) => uploadResults[index].status === "fulfilled"
        );
        const failedUploads = uploadResults.filter(
          (result) => result.status === "rejected"
        );
        const firstUploadFailure = uploadResults.find(
          (result) => result.status === "rejected"
        );
        const uploadFailureMessage =
          firstUploadFailure?.status === "rejected" &&
          firstUploadFailure.reason instanceof Error
            ? ` ${firstUploadFailure.reason.message}`
            : "";
        const createdLoss = parseNumberLoose(
          created.estimated_loss_amount ??
            created.estimated_loss ??
            created.loss_amount ??
            created.amount,
          parsedLoss ?? 0
        );

        const newItem: ClaimRecord = {
          id: String(created.id ?? nextId("CLM-DB")),
          claimNumber:
            typeof created.claim_number === "string"
              ? created.claim_number
              : undefined,
          cropName:
            cropOptions.find((c) => c.id === resolvedCropId)?.cropName ||
            cropName.trim() ||
            "Crop name unavailable",
          season,
          incidentType: payload.incident_type,
          areaAcres: parsedArea,
          estimatedLoss: created.estimated_loss_amount == null ? parsedLoss : createdLoss,
          status: formatStatusLabel(created.status ?? "submitted"),
          submittedDate: String(
            created.submitted_at ?? new Date().toISOString()
          ).slice(0, 10),
          geoTag: resolvedGeo,
          photoCount: persistedPhotos.length,
          evidencePhotos: persistedPhotos,
          attachedDocRecords: [],
          autoFetchedDocs: [],
          officerNote: "Claim was created in KIG. Review any officer updates in claim history.",
        };

        setClaims((prev) => [newItem, ...prev]);
        window.dispatchEvent(new CustomEvent("kig-claim-submitted", { detail: { claimNumber: newItem.claimNumber || newItem.id, photoUploadFailures: failedUploads.length } }));
        setSelectedClaim(newItem);
        setPhotos([]);
        setBannerMsg(
          failedUploads.length > 0
            ? `Claim ${newItem.claimNumber || newItem.id} was saved, but ${failedUploads.length} field photo(s) could not be uploaded.${uploadFailureMessage}`
            : `Claim ${newItem.claimNumber || newItem.id} saved to database.`
        );
        return;
      }

      reportFailure("Sign in to submit a claim and save it to your KIG account.");

    } catch (error) {
      reportFailure(error instanceof Error ? `Claim was not saved: ${error.message}` : "Could not reach the insurance API. No claim was saved.");
    } finally {
      setSubmitting(false);
    }
  };

  useEffect(() => {
    const onVoiceAction = (event: Event) => {
      const detail = (event as CustomEvent<{ action?: string; field?: string; value?: string | number; crop_name?: string }>).detail;
      const action = detail?.action;
      if (action === "OPEN_CAMERA") void startCamera();
      if (action === "CAPTURE_PHOTO") {
        if (cameraOpen) capturePhotoFromCamera();
        else setBannerMsg("Open the camera first, then say capture photo.");
      }
      if (action === "FILL_CLAIM_FIELD" && detail) {
        const value = String(detail.value ?? "");
        if (detail.field === "crop_id") {
          const crop = cropOptions.find((item) => String(item.id) === value || item.cropName.toLocaleLowerCase() === (detail.crop_name || value).toLocaleLowerCase());
          if (crop) { setSelectedCropId(String(crop.id)); setCropName(crop.cropName); setAreaAcres(String(crop.areaAcres)); }
        }
        if (detail.field === "incident_type") setIncidentType(value);
        if (detail.field === "area_acres") setAreaAcres(value);
        if (detail.field === "estimated_loss") setEstimatedLoss(value);
        if (detail.field === "policy_number") setPolicyNumber(value);
        setBannerMsg("Voice assistant updated the claim form. Review the values before submission.");
      }
      if (action === "SUBMIT_CLAIM") claimFormRef.current?.requestSubmit();
    };
    window.addEventListener("kig-voice-action", onVoiceAction);
    return () => window.removeEventListener("kig-voice-action", onVoiceAction);
  }, [cameraOpen, startCamera, capturePhotoFromCamera, cropOptions]);

  const selectedMapsUrl = selectedClaim
    ? buildMapsUrl(selectedClaim.geoTag)
    : null;
  const selectedDocs: RegisteredDoc[] = selectedClaim?.attachedDocRecords ?? [];

  return (
    <DashboardLayout
      role="farmer"
      title={t("insurance")}
      subtitle={t("claimsIntro")}
    >
      <div className="ins-stack">
        {bannerMsg && (
          <div role="status" className="ins-notice">
            {bannerMsg}
          </div>
        )}

        <section className="ins-kpis">
          <article className="ins-kpi-card accent-green">
            <span>TOTAL CLAIMS IN HISTORY</span>
            <strong>{filteredClaims.length}</strong>
            <small>
              {loading ? "Syncing..." : `Of ${claims.length} total filed`}
            </small>
          </article>

          <article className="ins-kpi-card accent-terracotta">
            <span>ESTIMATED LOSS REPORTED</span>
            <strong>₹{totalEstimatedLoss.toLocaleString("en-IN")}</strong>
            <small>Subject to survey & assessment</small>
          </article>

          <article className="ins-kpi-card accent-gold">
            <span>REGISTERED FARM RECORDS</span>
            <strong>{registeredDocs.length} Ready</strong>
            <small>From saved land and crop details</small>
          </article>
        </section>

        <section className="ins-panel">
          <div className="ins-panel-head">
            <FileCheck2 size={18} />
            <h3>
              Registered farm records used to complete your claim
            </h3>
          </div>
          <div className="ins-checklist">
            {registeredDocs.length === 0 && <div className="ins-check-item"><div><div>No land or crop records are linked yet.</div><small className="ins-meta"><Link to="/farmer/profile">Add land and crop details</Link></small></div></div>}
            {registeredDocs.map((doc) => (
              <div className="ins-check-item checked" key={doc.id}>
                <CheckCircle2 size={16} />
                <div>
                  <div>{doc.label}</div>
                  <small className="ins-meta">
                    {doc.referenceCode} · {doc.fetchedFrom}
                  </small>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="ins-grid">
          <form ref={claimFormRef} className="ins-panel ins-form" onSubmit={handleCreateClaim}>
            <div className="ins-panel-head">
              <PlusCircle size={18} />
              <h3>Log New Crop Loss Claim</h3>
            </div>

            {cropOptions.length > 0 ? (
              <div className="ins-field">
                <label htmlFor="ins-crop-select">Registered Crop Record</label>
                <select
                  id="ins-crop-select"
                  value={selectedCropId}
                  onChange={(e) => {
                    const nextCropId = e.target.value;
                    setSelectedCropId(nextCropId);
                    const found = cropOptions.find(
                      (c) => String(c.id) === nextCropId
                    );
                    if (found) {
                      setCropName(found.cropName);
                      setAreaAcres(String(found.areaAcres));
                      if (found.landId && landLocationById[found.landId]) {
                        setRegisteredLocationTag(landLocationById[found.landId]);
                      }
                    }
                  }}
                >
                  {cropOptions.map((opt) => (
                    <option key={opt.id} value={String(opt.id)}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div className="ins-field">No crop record is linked to your account. <Link to="/farmer/profile">Add land and crop details</Link> before submitting a claim.</div>
            )}

            <div className="ins-row-2">
              <div className="ins-field">
                <label htmlFor="ins-policy">Policy Number</label>
                <input
                  id="ins-policy"
                  type="text"
                  value={policyNumber}
                  onChange={(e) => setPolicyNumber(e.target.value)}
                />
              </div>

              <div className="ins-field">
                <label htmlFor="ins-provider">Insurance Provider</label>
                <input
                  id="ins-provider"
                  type="text"
                  value={insuranceProvider}
                  onChange={(e) => setInsuranceProvider(e.target.value)}
                />
              </div>
            </div>

            <div className="ins-row-2">
              <div className="ins-field">
                <label htmlFor="ins-season">Season</label>
                <select
                  id="ins-season"
                  value={season}
                  onChange={(e) => setSeason(e.target.value)}
                >
                  <option value={`Kharif ${new Date().getFullYear()}`}>{`Kharif ${new Date().getFullYear()}`}</option>
                  <option value={`Rabi ${new Date().getFullYear()}-${new Date().getFullYear() + 1}`}>{`Rabi ${new Date().getFullYear()}-${new Date().getFullYear() + 1}`}</option>
                  <option value={`Summer ${new Date().getFullYear()}`}>{`Summer ${new Date().getFullYear()}`}</option>
                </select>
              </div>

              <div className="ins-field">
                <label htmlFor="ins-area">Affected Area (Acres)</label>
                <input
                  id="ins-area"
                  type="number"
                  step="0.1"
                  min="0.1"
                  value={areaAcres}
                  onChange={(e) => setAreaAcres(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="ins-row-2">
              <div className="ins-field">
                <label htmlFor="ins-incident">Loss / Incident Type</label>
                <select
                  id="ins-incident"
                  value={incidentType}
                  onChange={(e) => setIncidentType(e.target.value)}
                  required
                >
                  <option value="" disabled>Select a loss type</option>
                  <option value="Dry Spell / Deficit Rainfall">
                    Dry Spell / Deficit Rainfall
                  </option>
                  <option value="Unseasonal Rain / Hailstorm">
                    Unseasonal Rain / Hailstorm
                  </option>
                  <option value="Flood / Waterlogging">
                    Flood / Waterlogging
                  </option>
                  <option value="Pest / Disease Outbreak">
                    Pest / Disease Outbreak
                  </option>
                </select>
              </div>

              <div className="ins-field">
                <label htmlFor="ins-loss">Estimated Loss (₹)</label>
                <input
                  id="ins-loss"
                  type="number"
                  min="0"
                  step="500"
                  value={estimatedLoss}
                  onChange={(e) => setEstimatedLoss(e.target.value)}
                />
              </div>
            </div>

            <div className="ins-field">
              <label htmlFor="ins-details">Incident details or date (optional)</label>
              <textarea id="ins-details" rows={3} value={incidentDescription} onChange={(event) => setIncidentDescription(event.target.value)} maxLength={4000} />
            </div>

            <div className="ins-field">
              <label>Farm location (device location when available)</label>
              <div className="ins-check-item checked">
                <MapPin size={16} />
                <div>
                  <div>
                    {activeLocationGeoTag
                      ? activeLocationGeoTag
                      : gpsStatus === "unavailable"
                        ? "Location unavailable in this browser; registered location may be used"
                        : "Device location not requested; registered location may be used"}
                  </div>
                  {gpsStatus !== "unavailable" && <button type="button" className="ins-secondary-btn" onClick={() => void refreshGps()}>Refresh device location</button>}
                  <small className="ins-meta">
                    {liveGpsTag
                      ? "Device location will be included when GPS coordinates are available"
                      : registeredLocationTag
                        ? "Resolved from your registered land/profile location"
                        : "Location is optional and may be left blank"}
                  </small>
                </div>
              </div>
            </div>

            <div className="ins-field">
              <label>
                Field Damage Photo (Click Photo via Camera — Optional)
              </label>
              <div className="ins-photo-actions">
                {!cameraOpen ? (
                  <button
                    type="button"
                    className="ins-secondary-btn"
                    onClick={startCamera}
                    disabled={cameraStarting}
                  >
                    <Video size={15} />
                    <span>
                      {cameraStarting ? "Requesting Camera..." : "Open Camera"}
                    </span>
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      className="ins-secondary-btn"
                      onClick={capturePhotoFromCamera}
                    >
                      <Camera size={15} />
                      <span>Click Photo</span>
                    </button>
                    <button
                      type="button"
                      className="ins-secondary-btn"
                      onClick={stopCamera}
                    >
                      <X size={15} />
                      <span>Close Camera</span>
                    </button>
                  </>
                )}
              </div>

              {cameraOpen && (
                <div className="ins-camera-box">
                  <video
                    ref={videoRef}
                    autoPlay
                    playsInline
                    muted
                    className="ins-camera-video"
                  />
                </div>
              )}

              {photos.length > 0 && (
                <div className="ins-photo-list">
                  {photos.map((p) => (
                    <div className="ins-photo-card" key={p.id}>
                      <img
                        src={p.previewUrl}
                        alt={p.fileName}
                        className="ins-photo-thumb"
                      />
                      <div className="ins-photo-meta">
                        <strong>{p.fileName}</strong>
                        <span>
                          {p.coords
                            ? `Location: ${p.coords} (${p.source})`
                            : `Source: ${p.source} (detecting location)`}
                        </span>
                        <span>
                          Captured: {p.capturedAt} · {p.sizeKb} KB
                        </span>
                      </div>
                      <button
                        type="button"
                        className="ins-mini-btn"
                        onClick={() => removePhoto(p.id)}
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <label className="ins-location-consent"><input type="checkbox" checked={allowUploadGps} onChange={(event) => setAllowUploadGps(event.target.checked)} disabled={!gpsLocation} />
                <span>Include my current device GPS coordinates and accuracy with uploaded claim photos. This records upload location, not original photo EXIF location.</span>
              </label>
            </div>

            <button
              type="submit"
              className="ins-submit-btn"
              disabled={submitting || cropOptions.length === 0}
            >
              <ShieldCheck size={16} />
              <span>
                {submitting
                  ? "Submitting claim..."
                  : "Submit Claim"}
              </span>
            </button>
          </form>

          <div className="ins-panel" id="my-claims">
            <div className="ins-panel-head-row">
              <div className="ins-panel-head">
                <History size={18} />
                <h3>Complete Claim History & Audit Log</h3>
              </div>

              <button
                type="button"
                className="ins-secondary-btn"
                onClick={handleExportCsv}
              >
                <Download size={14} />
                <span>Export CSV</span>
              </button>
            </div>

            <div className="ins-filter-bar">
              <div className="ins-search-box">
                <Search size={14} />
                <input
                  type="text"
                  value={historySearch}
                  onChange={(e) => setHistorySearch(e.target.value)}
                  placeholder="Search claim ID, crop, location..."
                  aria-label="Search claim history"
                />
              </div>

              <select
                aria-label="Filter claims by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="ins-select-sm"
              >
                <option value="all">All Statuses</option>
                <option value="Submitted">Submitted</option>
                <option value="Under Review">Under Review</option>
                <option value="Action Required">Action Required</option>
                <option value="Approved">Approved</option>
              </select>

              <select
                aria-label="Sort claim history"
                value={sortBy}
                onChange={(e) =>
                  setSortBy(
                    e.target.value as "recent" | "loss-desc" | "loss-asc"
                  )
                }
                className="ins-select-sm"
              >
                <option value="recent">Order Filed</option>
                <option value="loss-desc">Highest Loss</option>
                <option value="loss-asc">Lowest Loss</option>
              </select>

              {(statusFilter !== "all" ||
                historySearch.trim() !== "" ||
                sortBy !== "recent") && (
                <button
                  type="button"
                  className="ins-mini-btn"
                  onClick={() => {
                    setStatusFilter("all");
                    setHistorySearch("");
                    setSortBy("recent");
                  }}
                  title="Reset filters"
                >
                  <RotateCcw size={13} />
                </button>
              )}
            </div>

            {filteredClaims.length === 0 ? (
              <p className="ins-meta">
                No claims match your current search or status filter.
              </p>
            ) : (
              <div className="ins-claim-list">
                {filteredClaims.map((claim) => (
                  <article className="ins-claim-card" key={claim.id}>
                    <div className="ins-claim-top">
                      <div>
                        <strong>
                          {claim.claimNumber || claim.id} · {claim.cropName}
                        </strong>
                        <div className="ins-meta">
                          {claim.season} · {claim.areaAcres} acres ·{" "}
                          {claim.incidentType}
                        </div>
                      </div>
                      <span className="ins-status-pill">{claim.status}</span>
                    </div>

                    <div className="ins-claim-bottom">
                      <span>
                        Est. Loss:{" "}
                        <strong>
                          {claim.estimatedLoss === null ? "Not provided" : `₹${claim.estimatedLoss.toLocaleString("en-IN")}`}
                        </strong>
                      </span>
                      <span className="ins-meta">
                        Filed: {claim.submittedDate}
                      </span>
                    </div>

                    <div className="ins-claim-bottom">
                      <span className="ins-meta">
                        {claim.geoTag
                          ? `Location: ${claim.geoTag}`
                          : "Location: Pending"}
                        {" · "}
                        Photos: {claim.photoCount ?? 0}
                      </span>

                      <button
                        type="button"
                        className="ins-detail-toggle"
                        onClick={() => setSelectedClaim(claim)}
                      >
                        <Eye size={14} />
                        <span>View Full Details</span>
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        </section>

        {selectedClaim && (
          <div
            className="ins-modal-backdrop"
            role="dialog"
            aria-modal="true"
            aria-labelledby="ins-modal-title"
            onClick={() => setSelectedClaim(null)}
          >
            <div
              className="ins-modal-card"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="ins-modal-head">
                <div>
                  <span className="ins-modal-kicker">
                    CROP INSURANCE CLAIM DOSSIER
                  </span>
                  <h2 id="ins-modal-title">
                    {selectedClaim.claimNumber || selectedClaim.id} ·{" "}
                    {selectedClaim.cropName}
                  </h2>
                </div>
                <div className="ins-photo-actions">
                  <span className="ins-status-pill">
                    {selectedClaim.status}
                  </span>
                  <button
                    type="button"
                    className="ins-mini-btn"
                    onClick={() => setSelectedClaim(null)}
                    aria-label="Close claim details"
                  >
                    <X size={16} />
                  </button>
                </div>
              </div>

              <div className="ins-detail-grid">
                <div className="ins-detail-cell">
                  <span>SEASON</span>
                  <strong>{selectedClaim.season}</strong>
                </div>
                <div className="ins-detail-cell">
                  <span>AFFECTED AREA</span>
                  <strong>{selectedClaim.areaAcres} Acres</strong>
                </div>
                <div className="ins-detail-cell">
                  <span>ESTIMATED LOSS</span>
                  <strong>
                    {selectedClaim.estimatedLoss === null ? "Not provided" : `₹${selectedClaim.estimatedLoss.toLocaleString("en-IN")}`}
                  </strong>
                </div>
                <div className="ins-detail-cell">
                  <span>FILED DATE</span>
                  <strong>{selectedClaim.submittedDate}</strong>
                </div>
                <div className="ins-detail-cell ins-detail-span-2">
                  <span>LOSS / INCIDENT TYPE</span>
                  <strong>{selectedClaim.incidentType}</strong>
                </div>
                <div className="ins-detail-cell ins-detail-span-2">
                  <span>LOCATION GEO-TAG</span>
                  <div className="ins-claim-bottom">
                    <strong>
                      {selectedClaim.geoTag || "No location recorded"}
                    </strong>
                    {selectedMapsUrl && (
                      <a
                        href={selectedMapsUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="ins-detail-toggle"
                      >
                        <span>Open in Maps</span>
                        <ExternalLink size={13} />
                      </a>
                    )}
                  </div>
                </div>
              </div>

              <div className="ins-modal-section">
                <h4>Claim Processing Timeline</h4>
                <div className="ins-audit-steps">
                  <span>1. Claim Filed ({selectedClaim.submittedDate})</span>
                  <span>2. Supporting documents: {selectedDocs.length}</span>
                  <span>3. Field Verification: {selectedClaim.status}</span>
                </div>
              </div>

              <div className="ins-modal-section">
                <h4>
                  Supporting documents ({selectedDocs.length})
                </h4>
                <div className="ins-doc-table">
                  {selectedDocs.length === 0 && <p>No supporting documents were uploaded with this claim.</p>}
                  {selectedDocs.map((doc) => (
                    <div className="ins-doc-row" key={doc.id}>
                      <div>
                        <strong>{doc.label}</strong>
                        <div className="ins-meta">{doc.fetchedFrom}</div>
                      </div>
                      <span className="ins-status-pill">
                        {doc.referenceCode}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="ins-modal-section">
                <h4>
                  Captured Field Evidence ({selectedClaim.photoCount ?? 0}{" "}
                  Photo{(selectedClaim.photoCount ?? 0) === 1 ? "" : "s"})
                </h4>
                {selectedClaim.evidencePhotos &&
                selectedClaim.evidencePhotos.length > 0 ? (
                  <div className="ins-evidence-grid">
                    {selectedClaim.evidencePhotos.map((photo) => (
                      <figure className="ins-evidence-card" key={photo.id}>
                        <img src={photo.previewUrl} alt={photo.fileName} />
                        <figcaption>
                          <strong>{photo.fileName}</strong>
                          <span>
                            {photo.coords || "No location"} ·{" "}
                            {photo.capturedAt}
                          </span>
                        </figcaption>
                      </figure>
                    ))}
                  </div>
                ) : (
                  <p className="ins-meta">
                    {(selectedClaim.photoCount ?? 0) > 0
                      ? `${selectedClaim.photoCount} geo-tagged photo(s) recorded.`
                      : "No camera photo attached to this claim."}
                  </p>
                )}
              </div>

              {selectedClaim.officerNote && (
                <div className="ins-modal-section">
                  <h4>Officer & System Remarks</h4>
                  <p className="ins-note">{selectedClaim.officerNote}</p>
                </div>
              )}

              <div className="ins-modal-footer">
                <button
                  type="button"
                  className="ins-secondary-btn"
                  onClick={() => window.print()}
                >
                  <Printer size={15} />
                  <span>Print / Save Dossier</span>
                </button>
                <button
                  type="button"
                  className="ins-submit-btn"
                  onClick={() => setSelectedClaim(null)}
                >
                  <span>Close Details</span>
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
