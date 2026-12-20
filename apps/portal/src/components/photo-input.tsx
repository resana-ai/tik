"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

/**
 * A photo from the camera or the gallery. Before it is sent it is shrunk on the phone (long side 1600 px,
 * JPEG) so a card photo is a few hundred kilobytes on a weak connection. Without script the original is sent.
 */
export function PhotoInput({ name, label, required = false }: { name: string; label: string; required?: boolean }) {
  const t = useTranslations("photo");
  const id = useId();
  const [note, setNote] = useState<string | null>(null);

  const shrink = async (input: HTMLInputElement) => {
    const file = input.files?.[0];
    setNote(null);
    if (!file || !file.type.startsWith("image/")) return;
    let bitmap: ImageBitmap | undefined;
    try {
      bitmap = await createImageBitmap(file);
      if (input.files?.[0] !== file) return;
      const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(bitmap.width * scale);
      canvas.height = Math.round(bitmap.height * scale);
      canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.82));
      // A different document may have been chosen while the phone encoded the image.
      if (input.files?.[0] !== file) return;
      if (!blob || blob.size >= file.size) {
        setNote(t("ready", { kb: Math.round(file.size / 1024) }));
        return;
      }
      const transfer = new DataTransfer();
      transfer.items.add(new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" }));
      input.files = transfer.files;
      setNote(t("ready", { kb: Math.round(blob.size / 1024) }));
    } catch {
      if (input.files?.[0] === file) setNote(null);
    } finally {
      bitmap?.close();
    }
  };

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        name={name}
        type="file"
        accept="image/jpeg,image/png,application/pdf"
        capture="environment"
        required={required}
        onChange={(e) => void shrink(e.currentTarget)}
        className="block w-full rounded-control border border-line-strong bg-surface p-2 text-sm file:me-3 file:rounded-control file:border-0 file:bg-surface-2 file:px-3 file:py-2"
      />
      <p className="text-xs text-muted" aria-live="polite">
        {note ?? t("hint")}
      </p>
    </div>
  );
}
