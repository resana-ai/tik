"use client";

import { FileDrop } from "@resana/ui/file-drop";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

/**
 * One document or card photo: uploaded at once (scanned and encrypted by the API) and handed to the
 * form as a hidden field with the file's id. The browser keeps nothing of it.
 */
export function UploadField({
  name,
  label,
  kind = "document",
  onFileId,
}: {
  name: string;
  label: string;
  kind?: string;
  onFileId?: (id: string | null) => void;
}) {
  const t = useTranslations("upload");
  const [file, setFile] = useState<File | null>(null);
  const [fileId, setFileId] = useState("");
  const [progress, setProgress] = useState<number | undefined>();
  const current = useRef<XMLHttpRequest | null>(null);
  useEffect(
    () => () => {
      const request = current.current;
      current.current = null;
      request?.abort();
    },
    [],
  );

  const send = (picked: File | null) => {
    const previous = current.current;
    current.current = null;
    previous?.abort();
    setProgress(undefined);
    setFile(picked);
    setFileId("");
    onFileId?.(null);
    if (!picked) return;
    const body = new FormData();
    body.set("file", picked);
    body.set("kind", kind);
    const xhr = new XMLHttpRequest();
    current.current = xhr;
    xhr.open("POST", "/api/uploads");
    xhr.upload.onprogress = (e) => {
      if (current.current === xhr && e.lengthComputable && e.total > 0) {
        setProgress(Math.round((e.loaded / e.total) * 100));
      }
    };
    const failed = () => {
      if (current.current !== xhr) return;
      current.current = null;
      setProgress(undefined);
      setFile(null);
      toast({ title: t("failed"), tone: "danger" });
    };
    xhr.onload = () => {
      if (current.current !== xhr) return;
      if (![200, 201].includes(xhr.status)) return failed();
      let id: unknown;
      try {
        id = JSON.parse(xhr.responseText)?.file_id;
      } catch {
        return failed();
      }
      if (typeof id !== "string" || !id.trim()) return failed();
      current.current = null;
      setProgress(undefined);
      setFileId(id);
      onFileId?.(id);
    };
    xhr.onerror = failed;
    xhr.ontimeout = failed;
    xhr.timeout = 120000;
    setProgress(0);
    xhr.send(body);
  };

  return (
    <div>
      <FileDrop
        accept="image/jpeg,image/png,application/pdf"
        maxBytes={10 * 1024 * 1024}
        value={file}
        onChange={send}
        onReject={(reason) => toast({ title: reason === "size" ? t("tooLarge") : t("wrongType"), tone: "danger" })}
        label={label}
        hint={t("hint")}
        progress={progress}
      />
      <input type="hidden" name={name} value={fileId} />
    </div>
  );
}
