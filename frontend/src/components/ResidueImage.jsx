import { useEffect, useState } from "react";
import { api, demo } from "../api";
import { t } from "../locale";

export default function ResidueImage({ listingId, objectKey, alt }) {
  const [url, setUrl] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    setUrl(null);
    setFailed(false);

    if (!listingId || !objectKey || demo) return undefined;

    api
      .imageDownloadUrl(listingId, objectKey)
      .then((data) => {
        if (!active) return;
        if (data?.image_url) setUrl(data.image_url);
        else setFailed(true);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
    };
  }, [listingId, objectKey]);

  if (!objectKey || demo) return null;
  if (failed) {
    return (
      <p className="muted" style={{ fontSize: "0.85rem", marginTop: 8 }}>
        {t("Listing photo is temporarily unavailable.")}
      </p>
    );
  }
  if (!url) return null;

  return (
    <div style={{ marginTop: 10 }}>
      <img
        src={url}
        alt={alt || t("Crop residue photo")}
        onError={() => setFailed(true)}
        style={{
          width: "100%",
          maxHeight: 220,
          objectFit: "cover",
          borderRadius: 10,
          display: "block",
        }}
      />
    </div>
  );
}
