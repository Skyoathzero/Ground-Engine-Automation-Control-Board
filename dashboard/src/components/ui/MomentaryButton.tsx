import React, { useEffect, useRef } from 'react';
import { joinClasses } from './joinClasses';

export interface MomentaryButtonProps {
  active: boolean;
  disabled?: boolean;
  onPressStart: () => void;
  onPressEnd: () => void;
  className?: string;
  testId?: string;
  children: React.ReactNode;
}

export const MomentaryButton: React.FC<MomentaryButtonProps> = ({
  active,
  disabled = false,
  onPressStart,
  onPressEnd,
  className,
  testId,
  children,
}) => {
  const releaseRef = useRef(onPressEnd);
  releaseRef.current = onPressEnd;
  useEffect(() => {
    if (disabled) releaseRef.current();
    return () => releaseRef.current();
  }, [disabled]);

  return (
    <button
      type="button"
      disabled={disabled}
      data-testid={testId}
      className={joinClasses('momentary-btn', active && 'is-active', className)}
      onPointerDown={(event) => {
        if (disabled) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        onPressStart();
      }}
      onPointerUp={onPressEnd}
      onPointerCancel={onPressEnd}
      onLostPointerCapture={onPressEnd}
      onBlur={onPressEnd}
    >
      {children}
    </button>
  );
};
