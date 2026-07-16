import pandas as pd
import numpy as np

try:
    import torch    
    status_gpu = torch.cuda.is_available()
    if status_gpu:    
        _TORCH_AVAILABLE = True        
    else:
        _TORCH_AVAILABLE = False
except ImportError:
    torch = None
    _TORCH_AVAILABLE = False

IGNORE = {"", np.nan, None, np.inf, -np.inf, 'nan', 'NaN', 'no_need', 'No Need', 'None'}


def _get_device():
    """
    Cek apakah CUDA tersedia lewat torch.
    Return torch.device('cuda') kalau ada, None kalau tidak (torch tidak ada / CUDA tidak ada).
    """
    if not _TORCH_AVAILABLE:
        return None
    if torch.cuda.is_available():
        print(torch.cuda.get_device_name(0))
        return torch.device('cuda')
    
    return None


def normalize_df(out, columns):

    device = _get_device()
    use_gpu = device is not None

    def to_string_list(x):
        # Normalisasi ke list[str]
        if x is None or (isinstance(x, float) and pd.isna(x)):
            return np.array([], dtype=str)

        if isinstance(x, (list, tuple, np.ndarray)):
            return np.array(["" if (v is None or (isinstance(v, float) and pd.isna(v))) else str(v) for v in x], dtype=str)
        else:
            s = str(x).strip()
            items = [t.strip() for t in s.split(",") if t.strip()] if s else []
            return np.array(items, dtype=str)

    def _flatten_cols(cols):
        out_list = []
        for c in cols:
            if isinstance(c, (list, tuple)):
                out_list.extend(c)
            else:
                out_list.append(c)
        return out_list

    def _process_float_col(series):
        """
        Konversi ke float. Coercion string->number tetap di pandas (CPU),
        tapi fillna(0) + finite-check dijalankan di GPU kalau tersedia.
        """
        numeric = pd.to_numeric(series, errors='coerce')

        if use_gpu:
            arr = numeric.to_numpy(dtype='float64', na_value=np.nan)
            tensor = torch.tensor(arr, dtype=torch.float64, device=device)
            nan_mask = torch.isnan(tensor)
            tensor = torch.where(nan_mask, torch.zeros_like(tensor), tensor)
            result = tensor.detach().cpu().numpy()
            return pd.array(result, dtype='Float64')
        else:
            s = numeric.fillna(0).astype('Float64')
            s = s.apply(lambda x: float(x) if np.isfinite(x) else x)
            return s

    def _process_int_col(series):
        """
        Konversi ke Int64 nullable. NaN tetap jadi pd.NA (torch tidak support NA di int tensor,
        jadi mask NaN dihitung terpisah lalu digabung lagi setelah proses GPU).
        """
        numeric = pd.to_numeric(series, errors='coerce')

        if use_gpu:
            arr = numeric.to_numpy(dtype='float64', na_value=np.nan)
            tensor = torch.tensor(arr, dtype=torch.float64, device=device)
            nan_mask = torch.isnan(tensor).detach().cpu().numpy()
            # ganti NaN sementara jadi 0 supaya bisa di-cast ke int64 tanpa error
            safe_tensor = torch.where(torch.isnan(tensor), torch.zeros_like(tensor), tensor)
            int_arr = safe_tensor.to(torch.int64).detach().cpu().numpy()

            result = pd.array(
                [pd.NA if is_nan else int(v) for v, is_nan in zip(int_arr, nan_mask)],
                dtype='Int64'
            )
            return result
        else:
            s = numeric.apply(lambda x: int(x) if pd.notna(x) else pd.NA)
            s = s.astype('Int64')
            return s

    kol_all = columns.get('all', [])
    kol_flt = columns.get('float', [])
    kol_int = columns.get('integer', [])
    kol_arr = columns.get('array', [])
    kol_dtt = columns.get('datetime', [])
    kol_str = columns.get('string', [])

    kol_tbl = set(_flatten_cols(kol_all))

    if not kol_str:
        kol_str = [col for col in kol_tbl if col not in kol_flt and col not in kol_int and col not in kol_arr and col not in kol_dtt]

    # Apply conversions
    for col in kol_flt:
        if col not in kol_tbl:
            continue
        out[col] = _process_float_col(out[col])

    for col in kol_int:
        if col not in kol_tbl:
            continue
        out[col] = _process_int_col(out[col])

    for col in kol_arr:
        if col not in kol_tbl:
            continue
        out[col] = out[col].apply(to_string_list)

    for col in kol_dtt:
        if col not in kol_tbl:
            continue
        out[col] = pd.to_datetime(out[col], errors='coerce')

    for col in kol_str:
        if col not in kol_tbl:
            continue
        out[col] = out[col].astype(str)
        out[col] = out[col].replace(IGNORE, np.nan)

    data = out[kol_all].copy()

    # Final safeguard for array columns to ensure they are numpy arrays of strings
    for col in kol_arr:
        if col in data.columns:
            data[col] = data[col].apply(lambda x: np.array(x, dtype=str) if isinstance(x, (list, np.ndarray)) else np.array([], dtype=str))

    return data
