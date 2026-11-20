import React, { useState, useRef, KeyboardEvent, ClipboardEvent, useEffect } from "react";
import { cn } from "@/lib/utils";

export interface OtpInputProps {
  length?: number;
  value?: string;
  onChange?: (value: string) => void;
  disabled?: boolean;
  autoFocus?: boolean;
  className?: string;
  inputClassName?: string;
}

export const OtpInput: React.FC<OtpInputProps> = ({
  length = 6,
  value = "",
  onChange,
  disabled = false,
  autoFocus = false,
  className,
  inputClassName,
}) => {
  const [otp, setOtp] = useState<string[]>(
    Array.from({ length }, (_, i) => value[i] || "")
  );
  const inputRefs = useRef<(HTMLInputElement | null)[]>([]);

  // 更新内部状态并通知父组件
  const updateOtp = (newOtp: string[]) => {
    setOtp(newOtp);
    if (onChange) {
      onChange(newOtp.join(""));
    }
  };

  // 当外部value改变时，更新内部状态
  useEffect(() => {
    if (value) {
      const newOtp = Array.from({ length }, (_, i) => value[i] || "");
      setOtp(newOtp);
    }
  }, [value, length]);

  // 处理键盘输入
  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>, index: number) => {
    if (e.key === "Backspace") {
      if (index > 0 && !otp[index]) {
        // 当前输入框为空，且按下退格键，焦点移到前一个输入框
        const newOtp = [...otp];
        newOtp[index - 1] = "";
        updateOtp(newOtp);
        inputRefs.current[index - 1]?.focus();
      } else if (otp[index]) {
        // 当前输入框有值，清除当前值
        const newOtp = [...otp];
        newOtp[index] = "";
        updateOtp(newOtp);
      }
    } else if (e.key === "ArrowLeft" && index > 0) {
      // 左箭头，焦点移到前一个输入框
      inputRefs.current[index - 1]?.focus();
    } else if (e.key === "ArrowRight" && index < length - 1) {
      // 右箭头，焦点移到后一个输入框
      inputRefs.current[index + 1]?.focus();
    }
  };

  // 处理输入框的值变化
  const handleChange = (e: React.ChangeEvent<HTMLInputElement>, index: number) => {
    const value = e.target.value;
    
    // 只处理数字输入
    if (!/^\d*$/.test(value)) return;
    
    const digit = value.slice(-1);
    const newOtp = [...otp];

    if (digit) {
      // 输入了有效数字
      newOtp[index] = digit;
      updateOtp(newOtp);
      
      // 自动跳转到下一个输入框
      if (index < length - 1) {
        inputRefs.current[index + 1]?.focus();
      }
    }
  };

  // 处理粘贴事件
  const handlePaste = (e: ClipboardEvent<HTMLInputElement>, index: number) => {
    e.preventDefault();
    const pastedData = e.clipboardData.getData("text/plain").trim();
    
    // 只处理数字
    if (!/^\d+$/.test(pastedData)) return;
    
    const digits = pastedData.split("");
    const newOtp = [...otp];
    
    // 填充粘贴的数字
    for (let i = 0; i < Math.min(length - index, digits.length); i++) {
      newOtp[index + i] = digits[i];
    }
    
    updateOtp(newOtp);
    
    // 聚焦到最后填充的输入框之后的输入框
    const nextIndex = Math.min(index + digits.length, length - 1);
    inputRefs.current[nextIndex]?.focus();
  };

  return (
    <div className={cn("flex gap-2 justify-center", className)}>
      {Array.from({ length }).map((_, index) => (
        <input
          key={index}
          ref={(el) => (inputRefs.current[index] = el)}
          type="text"
          inputMode="numeric"
          pattern="[0-9]*"
          maxLength={1}
          value={otp[index] || ""}
          onChange={(e) => handleChange(e, index)}
          onKeyDown={(e) => handleKeyDown(e, index)}
          onPaste={(e) => handlePaste(e, index)}
          disabled={disabled}
          autoFocus={autoFocus && index === 0}
          className={cn(
            "w-12 h-12 text-center text-lg font-medium rounded-lg border-2 border-gray-300 bg-white text-gray-800 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 transition-all shadow-sm hover:border-gray-400",
            disabled && "opacity-50 cursor-not-allowed",
            inputClassName
          )}
        />
      ))}
    </div>
  );
};