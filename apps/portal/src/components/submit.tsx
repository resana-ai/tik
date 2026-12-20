"use client";

import { Button, type ButtonProps } from "@resana/ui/button";
import { useFormStatus } from "react-dom";

/** The form's button: blocks a second tap while the first is on its way (slow networks). */
export function Submit({ children, ...props }: ButtonProps) {
  const { pending } = useFormStatus();
  return (
    <Button type="submit" loading={pending} {...props}>
      {children}
    </Button>
  );
}
