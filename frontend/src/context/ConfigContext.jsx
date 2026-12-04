import { createContext, useContext, useEffect, useState } from "react";
import api from "@/lib/api";

const ConfigContext = createContext(null);

export function ConfigProvider({ children }) {
  const [config, setConfig] = useState({ video_teleconsultation_enabled: false, online_payment_enabled: false });
  const [lowBandwidth, setLowBandwidth] = useState(true);

  useEffect(() => {
    api.get("/config").then(({ data }) => setConfig(data)).catch(() => {});
  }, []);

  return (
    <ConfigContext.Provider value={{ config, setConfig, lowBandwidth, setLowBandwidth }}>
      {children}
    </ConfigContext.Provider>
  );
}

export const useConfig = () => useContext(ConfigContext);
