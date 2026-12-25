import { motion, useReducedMotion } from "framer-motion";
import type { ReactNode } from "react";

/** Page entrance. Turned off when the device asks for reduced motion. */
export function FadeIn({ children }: { children: ReactNode }) {
  const reduceMotion = useReducedMotion();
  return (
    <motion.div
      initial={reduceMotion ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="space-y-6"
    >
      {children}
    </motion.div>
  );
}
