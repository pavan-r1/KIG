import { useEffect, useMemo, useState } from "react";
import { RotateCcw, Search } from "lucide-react";
import DashboardLayout from "../../../components/DashboardLayout";
import { API_BASE_URL } from "../../../services/api";
import { useLanguage } from "../../../i18n";
import "./MandiForecast.css";

type TrendPoint = {
  date: string;
  modal: number;
  min: number;
  max: number;
};

type MarketComparison = {
  market: string;
  district: string;
  state: string;
  arrivalsQuantity: number | null;
  arrivalsUnit?: string | null;
  arrivalDate: string;
  minPrice: number | null;
  maxPrice: number | null;
  modalPrice: number;
  recordSource?: string;
  recordSourceUrl?: string;
};

type CommodityDataset = {
  commodity: string;
  dataStatus: "live";
  periodDays?: number | null;
  trendMarket?: string | null;
  lastUpdated: string | null;
  latestAvailableDate?: string | null;
  message?: string | null;
  source: string;
  sourceUrl: string;
  summary: {
    modalPrice: number;
    minPrice: number;
    maxPrice: number;
    change7d: string;
    trend?: "up" | "down" | "unknown";
  } | null;
  historicalTrend: TrendPoint[];
  marketComparisons: MarketComparison[];
};

const DEFAULT_COMMODITY = "Ragi";

async function fetchLiveMandiDataset(
  commodity: string,
  state: string,
  search: string,
  periodDays: number
): Promise<CommodityDataset | null> {
  const baseUrl = `${API_BASE_URL}/api/v1/mandi/live-prices`;

  const params = new URLSearchParams({
    commodity,
    ...(state !== "all" ? { state } : {}),
    ...(search.trim() ? { search: search.trim() } : {}),
    period_days: String(periodDays),
    limit: "500",
  });

  const res = await fetch(`${baseUrl}?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Mandi API returned ${res.status}`);
  }

  const data = (await res.json()) as CommodityDataset;
  return data?.marketComparisons ? data : null;
}

export default function MandiForecastPage() {
  const { t } = useLanguage();
  const [crops, setCrops] = useState<string[]>([]);
  const [selectedCrop, setSelectedCrop] = useState(DEFAULT_COMMODITY);
  const [selectedState, setSelectedState] = useState("all");
  const [searchKeyword, setSearchKeyword] = useState("");
  const [periodDays, setPeriodDays] = useState(7);

  const [liveDataset, setLiveDataset] = useState<CommodityDataset | null>(null);
  const [loadingLive, setLoadingLive] = useState(false);
  const [liveError, setLiveError] = useState("");

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/api/v1/mandi/commodities`);
        if (!response.ok) throw new Error("Live commodity feed unavailable");
        const data = await response.json() as { commodities?: string[] };
        if (active && data.commodities?.length) {
          setCrops(data.commodities);
          setSelectedCrop(data.commodities.includes(DEFAULT_COMMODITY) ? DEFAULT_COMMODITY : data.commodities[0]);
          return;
        }
      } catch { /* use the existing KIG commodity catalog when the public feed is down */ }
      try {
        const response = await fetch(`${API_BASE_URL}/api/v1/commodities?active_only=true`);
        const items = response.ok ? await response.json() as { name?: string }[] : [];
        if (active) {
          const names = items.map((item) => item.name).filter((name): name is string => Boolean(name));
          setCrops(names);
          setSelectedCrop(names.includes(DEFAULT_COMMODITY) ? DEFAULT_COMMODITY : names[0] ?? "");
        }
      } catch { if (active) setCrops([]); }
    })();
    return () => { active = false; };
  }, []);
  const effectiveCrop = crops.includes(selectedCrop) ? selectedCrop : crops[0] ?? "";

  useEffect(() => {
    let cancelled = false;

    async function loadLive() {
      if (!effectiveCrop) { setLoadingLive(false); setLiveDataset(null); return; }
      setLoadingLive(true);
      setLiveError("");

      try {
        const apiData = await fetchLiveMandiDataset(
          effectiveCrop,
          selectedState,
          searchKeyword,
          periodDays
        );
        if (cancelled) return;

        setLiveDataset(apiData);

        if (
          apiData &&
          selectedState !== "all" &&
          !apiData.marketComparisons.some(
            (m) => m.state.toLowerCase() === selectedState.toLowerCase()
          )
        ) {
          setSelectedState("all");
        }
      } catch (err) {
        if (!cancelled) {
          setLiveDataset(null);
          setLiveError(
            err instanceof Error
              ? `${err.message}. No sample or stale price is shown.`
              : "Live mandi feed unavailable. No sample or stale price is shown."
          );
        }
      } finally {
        if (!cancelled) {
          setLoadingLive(false);
        }
      }
    }

    loadLive();
    return () => {
      cancelled = true;
    };
  }, [effectiveCrop, selectedState, searchKeyword, periodDays]);

  const dataset = liveDataset;

  const states = useMemo(() => {
    const unique = new Set<string>();
    if (liveDataset) {
      liveDataset.marketComparisons.forEach((m) => unique.add(m.state));
    }
    return Array.from(unique);
  }, [liveDataset]);

  const filteredMarkets = useMemo(() => {
    const q = searchKeyword.trim().toLowerCase();
    return (dataset?.marketComparisons ?? []).filter((m) => {
      const matchesState = selectedState === "all" || m.state === selectedState;
      const matchesQuery =
        !q ||
        m.market.toLowerCase().includes(q) ||
        m.district.toLowerCase().includes(q) ||
        m.state.toLowerCase().includes(q);
      return matchesState && matchesQuery;
    });
  }, [dataset, searchKeyword, selectedState]);

  const maxModalPrice = useMemo(() => {
    if (!filteredMarkets.length) return 1;
    return Math.max(...filteredMarkets.map((m) => m.modalPrice), 1);
  }, [filteredMarkets]);

  const handleReset = () => {
    setSelectedCrop(crops[0] ?? "");
    setSelectedState("all");
    setSearchKeyword("");
    setPeriodDays(7);
  };

  return (
    <DashboardLayout
      role="farmer"
      title={t("mandi")}
      subtitle={t("marketInfo")}
    >
      <div className="mandi-stack">
        {loadingLive && (
          <div role="status" className="mandi-notice">
            Fetching latest mandi prices from backend API...
          </div>
        )}

        {liveError && (
          <div role="status" className="mandi-notice">
            {liveError}
          </div>
        )}

        <section className="mandi-panel mandi-filters">
          <div className="mandi-field">
            <label htmlFor="mandi-crop-select">Select commodity</label>
            <select
              id="mandi-crop-select"
              className="mandi-select"
              value={effectiveCrop}
              onChange={(e) => setSelectedCrop(e.target.value)}
            >
              {!crops.length && <option value="">No active commodities are configured</option>}
              {crops.map((crop) => (
                <option key={crop} value={crop}>
                  {crop}
                </option>
              ))}
            </select>
          </div>

          <div className="mandi-field">
            <label htmlFor="mandi-state-select">State / Region</label>
            <select
              id="mandi-state-select"
              className="mandi-select"
              value={selectedState}
              onChange={(e) => setSelectedState(e.target.value)}
            >
              <option value="all">All States</option>
              {states.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>

          <div className="mandi-field">
            <label htmlFor="mandi-history-range">History range</label>
            <select id="mandi-history-range" className="mandi-select" value={periodDays} onChange={(event) => setPeriodDays(Number(event.target.value))}>
              <option value={7}>7 days</option>
              <option value={30}>30 days</option>
            </select>
          </div>

          <div className="mandi-field">
            <label htmlFor="mandi-search-input">Search APMC Yard</label>
            <div className="mandi-search-wrap">
              <Search size={16} className="mandi-search-icon" />
              <input
                id="mandi-search-input"
                type="text"
                className="mandi-search"
                value={searchKeyword}
                onChange={(e) => setSearchKeyword(e.target.value)}
                placeholder="e.g. Bengaluru, Kolar, Mysuru..."
              />
            </div>
          </div>

          <button type="button" className="mandi-reset-btn" onClick={handleReset}>
            <RotateCcw size={15} />
            <span>Reset Filters</span>
          </button>
        </section>

        <section className="mandi-kpis">
          <article className="mandi-kpi-card accent-green">
            <span>AVERAGE MODAL PRICE · AVAILABLE MARKETS</span>
            <strong>{dataset?.summary ? `₹${dataset.summary.modalPrice.toLocaleString("en-IN")}` : "—"}</strong>
            <small>Latest available observation</small>
          </article>

          <article className="mandi-kpi-card accent-terracotta">
            <span>MINIMUM PRICE RECORDED</span>
            <strong>{dataset?.summary ? `₹${dataset.summary.minPrice.toLocaleString("en-IN")}` : "—"}</strong>
            <small>Per quintal · latest records in selection</small>
          </article>

          <article className="mandi-kpi-card accent-gold">
            <span>MAXIMUM AUCTION PRICE</span>
            <strong>{dataset?.summary ? `₹${dataset.summary.maxPrice.toLocaleString("en-IN")}` : "—"}</strong>
            <small>Highest reported rate</small>
          </article>

          <article className="mandi-kpi-card">
            <span>LATEST OBSERVATION</span>
            <strong className="mandi-kpi-date">{dataset?.lastUpdated || dataset?.latestAvailableDate || "—"}</strong>
            <small>
              {dataset ? <a href={dataset.sourceUrl} target="_blank" rel="noreferrer">{dataset.source}</a> : "No current record"}
            </small>
          </article>
        </section>

        <section className="mandi-charts-grid">
          <div className="mandi-panel">
            <h3>Recent Modal Price Trend</h3>
            <p className="mandi-subtext">{dataset?.trendMarket || "One market with enough dated records"} · {periodDays} day window</p>
            <p className="mandi-subtext">Daily modal price observations (₹ / Quintal)</p>
            <div className="mandi-trend-list">
              {(dataset?.historicalTrend ?? []).map((pt, idx) => (
                <div className="mandi-trend-row" key={`${pt.date}-${idx}`}>
                  <span className="mandi-trend-date">{pt.date}</span>
                  <span className="mandi-trend-val">₹{pt.modal.toLocaleString("en-IN")}</span>
                  <span className="mandi-trend-range">
                    Min ₹{pt.min.toLocaleString("en-IN")} – Max ₹{pt.max.toLocaleString("en-IN")}
                  </span>
                </div>
              ))}
              {!dataset?.historicalTrend.length && <p className="mandi-empty">{dataset?.message || "Historical observations are unavailable for this selection."}{dataset?.latestAvailableDate ? ` Last feed record: ${dataset.latestAvailableDate}.` : ""}</p>}
            </div>
          </div>

          <div className="mandi-panel">
            <h3>Cross-Mandi Price Comparison</h3>
            <p className="mandi-subtext">Relative modal rates across matching APMC yards</p>
            {filteredMarkets.length === 0 ? (
              <p className="mandi-empty">{dataset?.message || "No APMC price records match this selection."}{dataset?.latestAvailableDate ? ` Last feed record: ${dataset.latestAvailableDate}.` : ""}</p>
            ) : (
              <div className="mandi-bar-list">
                {filteredMarkets.map((m, idx) => {
                  const pct = Math.max(12, Math.round((m.modalPrice / maxModalPrice) * 100));
                  return (
                    <div className="mandi-bar-item" key={`${m.market}-${m.district}-${idx}`}>
                      <div className="mandi-bar-label">
                        <span>{m.market}</span>
                        <strong>₹{m.modalPrice.toLocaleString("en-IN")}</strong>
                      </div>
                      <div className="mandi-bar-track">
                        <div className="mandi-bar-fill" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>

        <section className="mandi-panel mandi-table-wrap">
          <div className="mandi-table-head">
            <h3>Regional Mandi Directory & Daily Arrivals</h3>
            <span className="mandi-subtext">Showing records for {effectiveCrop} · Source: {dataset?.source || "data.gov.in AGMARKNET"}</span>
            <span className="mandi-subtext">Feed fields: commodity, state, district, market, variety, grade, arrival date and min/max/modal prices. Arrival quantity is not included in the current response.</span>
          </div>

          {filteredMarkets.length === 0 ? (
            <p className="mandi-empty">
              {dataset?.message || `No ${effectiveCrop || "commodity"} market records were found for the selected filters.`}{dataset?.latestAvailableDate ? ` Latest available feed date: ${dataset.latestAvailableDate}.` : ""} Source: <a href={dataset?.sourceUrl || "https://data.gov.in/"} target="_blank" rel="noreferrer">data.gov.in AGMARKNET</a>. Try a 30-day window or another commodity.
            </p>
          ) : (
            <table className="mandi-table">
              <thead>
                <tr>
                  <th>APMC Market Yard</th>
                  <th>District</th>
                  <th>State</th>
                  <th>Market Date</th>
                  <th>Arrival Quantity</th>
                  <th>Min Price</th>
                  <th>Max Price</th>
                  <th>Modal Price</th>
                </tr>
              </thead>
              <tbody>
                {filteredMarkets.map((m, idx) => (
                  <tr key={`${m.market}-${m.district}-${idx}`}>
                    <td>
                      <strong>{m.market}</strong>
                      {m.recordSource && (
                        <div className="mandi-row-source">
                          Source:{" "}
                          {m.recordSourceUrl ? (
                            <a href={m.recordSourceUrl} target="_blank" rel="noreferrer">
                              {m.recordSource}
                            </a>
                          ) : (
                            m.recordSource
                          )}
                        </div>
                      )}
                    </td>
                    <td>{m.district}</td>
                    <td>{m.state}</td>
                    <td>{m.arrivalDate || "Date unavailable"}</td>
                    <td>{m.arrivalsQuantity == null ? "—" : `${m.arrivalsQuantity}${m.arrivalsUnit ? ` ${m.arrivalsUnit}` : " (unit as reported)"}`}</td>
                    <td>{m.minPrice == null ? "—" : `₹${m.minPrice.toLocaleString("en-IN")}`}</td>
                    <td>{m.maxPrice == null ? "—" : `₹${m.maxPrice.toLocaleString("en-IN")}`}</td>
                    <td>
                      <strong>₹{m.modalPrice.toLocaleString("en-IN")}</strong>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </DashboardLayout>
  );
}
