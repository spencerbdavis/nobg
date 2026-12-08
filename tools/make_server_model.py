"""Build an optimized CPU server model: ISNet-general, main output only, INT8 dynamic quantization.
Usage:
    python tools/make_server_model.py models/isnet_general.onnx models/isnet_general_int8.onnx
Set NOBG_MODEL=/models/isnet_general_int8.onnx in .env to use it (~1.5-2.5x faster on CPU).
"""
import sys
import warnings

warnings.filterwarnings("ignore")
import onnx  # noqa: E402
from onnxruntime.quantization import QuantType, quantize_dynamic  # noqa: E402

src, dst = sys.argv[1], sys.argv[2]
m = onnx.load(src)
main_only = "/tmp/isnet_main.onnx"
onnx.utils.extract_model(src, main_only, [m.graph.input[0].name], [m.graph.output[0].name])
quantize_dynamic(main_only, dst, weight_type=QuantType.QUInt8)
print("wrote", dst)
