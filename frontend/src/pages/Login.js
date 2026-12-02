import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { LogIn, User } from 'lucide-react';
import { PanelMarca, Sello } from '../components/Marca';

const Login = () => {
  const [loginType, setLoginType] = useState('participant');
  const [cedula, setCedula] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { adminLogin, participantLogin } = useAuth();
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
        const data = await participantLogin(cedula);
        navigate('/participant', { state: { participant: data } });
      } else {
        await adminLogin(email, password);
        navigate('/admin');
      }
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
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
            <p className="text-2xl italic text-[#9C7A2E] mt-1 mb-3" style={{ fontFamily: 'Georgia, serif' }}>
              Johana Estrada
            </p>
            <p className="text-base font-medium text-[#5B6B84]">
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

            <form onSubmit={handleSubmit} className="space-y-4">
              {loginType === 'participant' ? (
                <div>
                  <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
                    Número de Cédula
                  </label>
                  <input
                    data-testid="input-cedula"
                    type="text"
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
                    <input
                      data-testid="input-password"
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
                      placeholder="••••••••"
                    />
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
