import { useState } from "react";
import { titleName } from "@/lib/format";

// Avatar utilisateur : photo Google si disponible, sinon initiales.
export const UserAvatar = ({ user, size = "w-9 h-9", testId = "user-avatar" }) => {
  const [broken, setBroken] = useState(false);
  const initials = titleName(user?.name || "?").replace(/^Dr\s+/, "").split(" ").filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  if (user?.avatar_url && !broken) {
    return <img src={user.avatar_url} alt={titleName(user.name)} referrerPolicy="no-referrer" onError={() => setBroken(true)}
      className={`${size} rounded-full object-cover ring-2 ring-white shadow-sm shrink-0`} data-testid={testId} />;
  }
  return (
    <span className={`${size} rounded-full bg-[#E8EEF9] text-[#1F5FD1] font-heading font-bold text-sm flex items-center justify-center ring-2 ring-white shrink-0`} data-testid={`${testId}-initials`}>
      {initials}
    </span>
  );
};
