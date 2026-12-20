"use client";

import { useEffect, useRef } from "react";

/** A random id kept on this device, so Tik can tell when a referee answered from the candidate's own phone. It is never shown. */
export function DeviceId() {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    try {
      let id = localStorage.getItem("tik_device");
      if (!id) {
        id = crypto.randomUUID();
        localStorage.setItem("tik_device", id);
      }
      if (ref.current) ref.current.value = id;
    } catch {
      /* private mode: no id, no signal */
    }
  }, []);
  return <input ref={ref} type="hidden" name="device_id" />;
}
