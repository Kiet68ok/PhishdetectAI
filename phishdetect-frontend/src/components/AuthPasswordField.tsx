import { useState, type InputHTMLAttributes } from "react";
import { Eye, EyeOff } from "lucide-react";

export function AuthPasswordField({ label, id, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; id: string }) {
  const [visible, setVisible] = useState(false);
  return <div className="auth-field">
    <label htmlFor={id}>{label}</label>
    <div className="auth-password">
      <input {...props} id={id} type={visible ? "text" : "password"} className="input-field" />
      <button type="button" disabled={props.disabled} aria-controls={id} aria-pressed={visible}
        aria-label={`${visible ? "Ẩn" : "Hiện"} ${label.toLowerCase()}`} onClick={() => setVisible(v => !v)}>
        {visible ? <EyeOff size={18} /> : <Eye size={18} />}
      </button>
    </div>
  </div>;
}
