import { Link } from "react-router-dom";

// Écran vide utile : grande icône, titre, phrase et une action.
export const EmptyState = ({ icon: Icon, title, text, testId }) => (
  <div className="flex flex-col items-center text-center px-6 py-12 max-w-md mx-auto" data-testid={testId}>
    <span className="w-20 h-20 rounded-3xl bg-[#E8EEF9] flex items-center justify-center mb-5"><Icon className="w-9 h-9 text-[#1F5FD1]" /></span>
    <h2 className="font-heading font-bold text-lg text-[#0B3A5C]" data-testid={`${testId}-title`}>{title}</h2>
    {text && <p className="text-sm text-[#5F7085] mt-2">{text}</p>}
    <Link to="/annuaire" className="mt-5 inline-flex items-center justify-center min-h-[48px] px-8 rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white text-sm font-semibold" data-testid={`${testId}-find`}>Trouver un médecin</Link>
  </div>
);
