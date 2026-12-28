"""ausgeben.py NETZ.pt ZIEL.onnx: Netz für das Cockpit speichern, das ohne PyTorch mit OpenCV läuft"""
import sys, torch; from netz import *
N = lade(sys.argv[1]); N.eval(); torch.onnx.export(N, torch.zeros(1, 3, 360, 480), sys.argv[2], input_names=['bild'], output_names=['karte', 'fein'], opset_version=18, dynamo=False)
