import cv2
import argparse


def ouvrir_source(source):
    """source = '0' pour la webcam, sinon chemin d'un fichier vidéo."""
    if str(source).isdigit():
        source = int(source)
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise RuntimeError(f"Impossible d'ouvrir la source : {source}")
    return cap


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="0",
                        help="0 pour la webcam ou chemin vers une vidéo")
    args = parser.parse_args()

    cap = ouvrir_source(args.source)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    print(f"Source ouverte, FPS = {fps}")

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        cv2.imshow("Flux", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
