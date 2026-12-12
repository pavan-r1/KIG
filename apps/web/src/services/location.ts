export type FarmerLocation = {
  latitude: number;
  longitude: number;
  accuracy: number;
  timestamp: number;
};

export class LocationError extends Error {
  readonly code?: number;
  constructor(message: string, code?: number) { super(message); this.code = code; }
}

/** One-shot location only. Calling this function is the user's explicit location consent. */
export function getCurrentLocation(): Promise<FarmerLocation> {
  if (!navigator.geolocation) return Promise.reject(new LocationError("Location is not supported in this browser."));
  return new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(
    ({ coords, timestamp }) => resolve({ latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy, timestamp }),
    (error) => reject(new LocationError(
      error.code === error.PERMISSION_DENIED ? "Location permission was denied." :
        error.code === error.POSITION_UNAVAILABLE ? "Your location is unavailable." : "Location request timed out.",
      error.code,
    )),
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
  ));
}
