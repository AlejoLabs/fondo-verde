import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { LogIn, User, Eye, EyeOff } from 'lucide-react';
import { PanelMarca, Sello } from '../components/Marca';

const Login = () => {
  const [cedula, setCedula] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [verClave, setVerClave] = useState(false);
  const { adminLogin, participantLogin, sesionPerdida } = useAuth();
  const [loginType, setLoginType] = useState(sesionPerdida ? 'admin' : 'participant');
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (loginType === 'participant') {
        if (!cedula.trim()) {
          setError('Por favor ingresa tu cédula');
          setLoading(false);
          return;
        }
        const data = await participantLogin(cedula.trim());
        navigate('/participant', { state: { participant: data } });
      } else {
        await adminLogin(email.trim(), password);
        navigate('/admin');
      }
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (!err.response) {
        setError('No hay conexión con el servidor. Revisa tu internet e intenta de nuevo.');
      } else if (err.response.status === 429) {
        setError('Demasiados intentos. Espera un minuto y vuelve a intentar.');
      } else if (loginType === 'admin' && err.response.status === 401) {
        setError('Correo o contraseña incorrectos. Toca el ojo para ver la contraseña: el celular puede estar poniendo una guardada que ya no sirve.');
      } else if (typeof detail === 'string') {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError(detail.map(e => e.msg || JSON.stringify(e)).join(' '));
      } else {
        setError('Error al iniciar sesión');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col md:flex-row" style={{ fontFamily: 'Manrope, sans-serif' }}>
      <div className="hidden md:flex md:w-1/2">
        <PanelMarca />
      </div>

      <div className="flex-1 flex items-center justify-center p-6 md:p-12 bg-[#F9F8F6]">
        <div className="w-full max-w-md">
          <div className="mb-8">
            <div className="md:hidden mb-4"><Sello size={72} /></div>
            <h1 className="text-4xl md:text-5xl italic text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
              Fondo de Ahorro
            </h1>
            <p className="text-base font-medium text-[#5B6B84] mt-3">
              Ahorra con confianza, recibe con seguridad
            </p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 mb-6">
            <div className="flex gap-2 mb-6">
              <button
                data-testid="tab-participant"
                onClick={() => setLoginType('participant')}
                className={`flex-1 py-3 px-4 rounded-xl font-bold transition-all ${
                  loginType === 'participant'
                    ? 'bg-[#13294B] text-white'
                    : 'bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB]'
                }`}
              >
                <User className="inline-block w-4 h-4 mr-2" />
                Participante
              </button>
              <button
                data-testid="tab-admin"
                onClick={() => setLoginType('admin')}
                className={`flex-1 py-3 px-4 rounded-xl font-bold transition-all ${
                  loginType === 'admin'
                    ? 'bg-[#13294B] text-white'
                    : 'bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB]'
                }`}
              >
                <LogIn className="inline-block w-4 h-4 mr-2" />
                Administrador
              </button>
            </div>

            {sesionPerdida && !error && (
              <div data-testid="aviso-sesion" className="bg-[#FBF3E0] border border-[#8A6A1F]/40 text-[#8A6A1F] rounded-xl px-4 py-3 text-sm font-medium mb-4">
                Tu sesión se cerró. Vuelve a ingresar.
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {loginType === 'participant' ? (
                <div>
                  <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
                    Número de Cédula
                  </label>
                  <input
                    data-testid="input-cedula"
                    type="text"
                    inputMode="numeric"
                    value={cedula}
                    onChange={(e) => setCedula(e.target.value)}
                    className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
                    placeholder="Ingresa tu cédula"
                  />
                </div>
              ) : (
                <>
                  <div>
                    <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
                      Email
                    </label>
                    <input
                      data-testid="input-email"
                      type="email"
                      autoComplete="username"
                      autoCapitalize="none"
                      autoCorrect="off"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
                      placeholder="correo@ejemplo.com"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
                      Contraseña
                    </label>
                    <div className="relative">
                      <input
                        data-testid="input-password"
                        type={verClave ? 'text' : 'password'}
                        autoComplete="current-password"
                        autoCapitalize="none"
                        autoCorrect="off"
                        spellCheck={false}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl pl-4 pr-12 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
                        placeholder="••••••••"
                      />
                      <button
                        type="button"
                        data-testid="ver-clave"
                        onClick={() => setVerClave(!verClave)}
                        aria-label={verClave ? 'Ocultar contraseña' : 'Ver contraseña'}
                        className="absolute right-1 top-1/2 -translate-y-1/2 p-3 text-[#5B6B84]"
                      >
                        {verClave ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                      </button>
                    </div>
                  </div>
                </>
              )}

              {error && (
                <div data-testid="error-message" className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium">
                  {error}
                </div>
              )}

              <button
                data-testid="login-submit-button"
                type="submit"
                disabled={loading}
                className="w-full bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {loading ? 'Cargando...' : 'Ingresar'}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Login;
