from PySide6.QtCore import QDir, Qt, Signal, QSize, QUrl, QEvent
from PySide6.QtGui import QDesktopServices, QAction, QIcon, QShortcut, QKeySequence
from PySide6.QtWidgets import ( QFileSystemModel, QTreeView, QMainWindow, QApplication, QListView, QStackedWidget, QToolBar, QMenu,
                               QInputDialog, QMessageBox )
import os, shutil, subprocess, sys
from send2trash import send2trash

class Explorer(QMainWindow):
    zoom_cambiado = Signal(int) # Señal para que pueda detectar el cambio de Zoom. Int porque Zoom es un número
    def __init__(self):
        super().__init__() # Inicia el parent
        self.setWindowTitle("File Explorer") # Título de la ventana
        
        # Listas para poder llevar cuenta de las rutas exploradas. Esto nos servirá para los botones de atrás y adelante
        self.historial = [] 
        self.adelante = []

        # Nivel de Zoom
        self.zoom = 0

        self.ruta_actual = QDir.rootPath()
        self.toolbar()

        # Atajos de Teclado
        QShortcut(QKeySequence("CTRL+C"), self, context=Qt.ShortcutContext.WidgetWithChildrenShortcut).activated.connect(self.copiar_shortcut)
        QShortcut(QKeySequence("CTRL+V"), self).activated.connect(self.pegar)
        QShortcut(QKeySequence("Del"), self).activated.connect(self.eliminar_shortcut)
        QShortcut(QKeySequence("CTRL+O"), self).activated.connect(self.abrir_shortcut)
        QShortcut(QKeySequence("F2"), self).activated.connect(self.renombrar_shortcut)
        QShortcut(QKeySequence("Backspace"), self).activated.connect(self.toolbar_boton_atras)
        QShortcut(QKeySequence("F5"), self).activated.connect(lambda: self.model.setRootPath(self.model.rootPath()))

        # Inicialización de la vista de Sistema
        self.model = QFileSystemModel()
        self.model.setRootPath("") # Toma la ruta por donde empezar a mostrar el sistema. Sin esto, no aparece nada

        # Cada una de las vistas que hay, una por cada nivel de Zoom
        tree_view = self.vista_arbol()
        list_view = self.vista_lista()
        list_small = self.vista_small()
        list_medium = self.vista_medium()
        list_big = self.vista_big()

        # Con esto no aseguramos de poder hacer click derecho e izquierdo independientemente del nivel de Zoom
        self.vistas = [self.vistarbol, self.vistalista, self.minivista, self.mediavista, self.macrovista]
        for vista in self.vistas:
            vista.viewport().installEventFilter(self)
            vista.selectionModel().selectionChanged.connect(self.actualizar_seleccion)
        self.vista_activa = self.vistarbol  # Vista activa por defecto

        self.contenedor = QStackedWidget()
        vistas = [tree_view, list_view, list_small, list_medium, list_big]
        for vista in vistas:
            self.contenedor.addWidget(vista) # Se añade cada vista al Widget. Como es un Stacked, se pueden poner varias

        self.zoom_cambiado.connect(self.set_zoom) # Recibe el valor gracias al Signal(int) y al emit
        self.setCentralWidget(self.contenedor)

    # Obtiene la ruta relativa de las imágenes. Importante para compilarlo en exe
    def ruta_imagenes(self, ruta_relativa):
        if hasattr(sys, '_MEIPASS'): # MEIPASS es la carpeta donde Pyinstaller extrae los archivos al ejecutar el ejecutable
            return os.path.join(sys._MEIPASS, ruta_relativa)
        return os.path.join(os.path.dirname(__file__), ruta_relativa)
    
    # Menú contextual para el click derecho
    def eventFilter(self, objeto, evento): 
        if evento.type() == QEvent.Type.MouseButtonRelease: # Si se suelta...
            if evento.button() == Qt.MouseButton.RightButton: # ... el click derecho
                index = self.vista_activa.indexAt(evento.pos()) # Obtenemos el índice (coordenada) del objeto que hemos pinchado
                
                # Creación de los menús. Nuevo es un submenú
                menu = QMenu(self)
                nuevo = QMenu("Nuevo", self)

                # Nuevo Archivo
                nuevo_file = QAction("Nuevo Archivo", self)
                nuevo_file.triggered.connect(lambda: self.nuevo_file()) 
                nuevo.addAction(nuevo_file)

                # Nueva Carpeta
                nuevo_folder = QAction("Nueva Carpeta", self)
                nuevo_folder.triggered.connect(lambda: self.nuevo_folder())
                nuevo.addAction(nuevo_folder)
                
                menu.addMenu(nuevo)
                
                # Abrir
                abrir = QAction("Abrir", self)
                abrir.triggered.connect(lambda: self.abrir(index))
                menu.addAction(abrir)

                # Copiar
                copiar = QAction("Copiar", self)
                copiar.triggered.connect(lambda: self.copiar(index))
                self.index_contextual = self.vista_activa.indexAt(evento.pos()) # Importante para obtener el índice en otros casos
                menu.addAction(copiar)

                # Pegar
                pegar = QAction("Pegar", self)
                pegar.triggered.connect(lambda: self.pegar())
                menu.addAction(pegar)

                # Eliminar
                eliminar = QAction("Eliminar", self)
                eliminar.triggered.connect(lambda: self.eliminar(index))
                menu.addAction(eliminar)

                # Cambiar Nombre
                renombrar = QAction("Cambiar Nombre", self)
                renombrar.triggered.connect(lambda: self.renombrar(index))
                menu.addAction(renombrar)

                # Actualizar
                actualizar = QAction("Actualizar", self)
                actualizar.triggered.connect(lambda: self.model.setRootPath(self.model.rootPath()))
                menu.addAction(actualizar)

                menu.exec(evento.globalPosition().toPoint())

        return super().eventFilter(objeto, evento) # Le devolvemos a la función parent el resultado

    # Funciones para que los atajos de teclado puedan encontrar el índice correcto
    def copiar_shortcut(self):
        if hasattr(self, 'index_contextual'): # Hasattr se asegura de que exista self.index_contextual
            self.copiar(self.index_contextual)

    def abrir_shortcut(self):
        if hasattr(self, 'index_contextual'):
            self.abrir(self.index_contextual)

    def eliminar_shortcut(self):
        if hasattr(self, 'index_contextual'):
            self.eliminar(self.index_contextual)

    def renombrar_shortcut(self):
        if hasattr(self, 'index_contextual'):
            self.renombrar(self.index_contextual)

    # Con esta función compruebo si se está pulsando el CTRL
    def keyPressEvent(self, event):
        self.control = event.keyCombination().key()

    # Con esta función compruebo si se ha soltado el CTRL
    def keyReleaseEvent(self, event):
        self.control = 0

    # Comprobamos hacia donde se mueve la rueda del ratón (si se mueve) y cambiamos el valor de zoom en base a ello
    def wheelEvent(self, event): 
        self.numDegrees = event.angleDelta().y() / 8
        try:
            if self.control == 16777249 and self.numDegrees > 0:
                self.zoom += 1
            elif self.control == 16777249 and self.numDegrees < 0:
                self.zoom -= 1
        except AttributeError: # Si se mueve la rueda del ratón antes de pulsar control, lo detecta y da error ya que control no existe. Es inofensivo pero feo
            pass
        
        # Nivel máximo de Zoom es 4 y el mínimo es 0
        if self.zoom > 4:
            self.zoom = 4
        elif self.zoom < 0:
            self.zoom = 0

        self.zoom_cambiado.emit(self.zoom) # Acciona el signal y le pasa el valor a los métodos conectados

    def set_zoom(self, zoom=0): # El Zoom predeterminado es 0 (detalle)
        if self.zoom == 0:
            self.contenedor.setCurrentIndex(0) # Le dice al contenedor que debe usar la vista que tiene en su índice 0

            # Le dice a la vista que debe situarse en la ruta actual, sea cual sea. Sin esto, al cambiar de zoom, se cambia la carpeta
            self.vistarbol.setRootIndex(self.model.index(self.ruta_actual)) 

            self.vista_activa = self.vistarbol
        if self.zoom == 1:
            self.contenedor.setCurrentIndex(1)
            self.vistalista.setRootIndex(self.model.index(self.ruta_actual))
            self.vista_activa = self.vistalista
        if self.zoom == 2:
            self.contenedor.setCurrentIndex(2)
            self.minivista.setRootIndex(self.model.index(self.ruta_actual))
            self.vista_activa = self.minivista
        if self.zoom == 3:
            self.contenedor.setCurrentIndex(3)
            self.mediavista.setRootIndex(self.model.index(self.ruta_actual))
            self.vista_activa = self.mediavista
        if self.zoom == 4:
            self.contenedor.setCurrentIndex(4)
            self.macrovista.setRootIndex(self.model.index(self.ruta_actual))
            self.vista_activa = self.macrovista
    
    def vista_arbol(self):
        self.vistarbol = QTreeView() # Inicio la vista de árbol
        self.vistarbol.setModel(self.model)
        self.vistarbol.setAnimated(True)
        self.vistarbol.doubleClicked.connect(self.abrir) # Si hacemos doble click en un objeto, se abre. 
        return self.vistarbol

    def vista_lista(self):
        self.vistalista = QListView()
        self.vistalista.setModel(self.model)
        self.vistalista.setViewMode(QListView.ViewMode.IconMode)
        self.vistalista.setIconSize(QSize(30, 30)) # Importante cambiar el tamaño de los iconos en cada uno
        self.vistalista.setGridSize(QSize(30, 30))
        self.vistalista.doubleClicked.connect(self.abrir)
        return self.vistalista
    
    def vista_small(self):
        self.minivista = QListView()
        self.minivista.setModel(self.model)
        self.minivista.setViewMode(QListView.ViewMode.IconMode)
        self.minivista.setIconSize(QSize(50, 50))
        self.vistalista.setGridSize(QSize(50, 50))
        self.minivista.doubleClicked.connect(self.abrir)
        return self.minivista
    
    def vista_medium(self):
        self.mediavista = QListView()
        self.mediavista.setModel(self.model)
        self.mediavista.setViewMode(QListView.ViewMode.IconMode)
        self.mediavista.setIconSize(QSize(80, 80))
        self.vistalista.setGridSize(QSize(80, 80))
        self.mediavista.doubleClicked.connect(self.abrir)
        return self.mediavista
    
    def vista_big(self):
        self.macrovista = QListView()
        self.macrovista.setModel(self.model)
        self.macrovista.setViewMode(QListView.ViewMode.IconMode)
        self.macrovista.setIconSize(QSize(120, 120))
        self.vistalista.setGridSize(QSize(120, 120))
        self.macrovista.doubleClicked.connect(self.abrir)
        return self.macrovista

    # Funciones del menú contextual
    def nuevo_file(self):
        archivo, ok = QInputDialog.getText(self, "Nuevo Archivo", "Nombre del Archivo:")
        if ok and archivo: # Importante el ok para asegurarnos de que el usuario le haya pulsado OK y no Cancelar
            # Sólo lo abre. Utilizo with open y no solo open ya que automáticamente cierra el archivo al cerrar, así se cierre por un error o intencionalmente
            with open(os.path.normpath(os.path.join(self.ruta_actual, archivo)), 'x') as file: # Normpath normaliza la ruta y join une las rutas de ambas variables
                pass

    def nuevo_folder(self):
        carpeta, ok = QInputDialog.getText(self, "Nueva Carpeta", "Nombre de la Carpeta:")
        if ok and carpeta:
            os.makedirs(os.path.normpath(os.path.join(self.ruta_actual, carpeta)))
    
    def abrir(self, index):
        vista = self.sender() # Self.sender indica qué vista ha invocado qué función
        if not isinstance(vista, (QTreeView, QListView)): # Si no es una vista la que lo invoca,
            vista = self.vista_activa # establece la vista manualmente
        
        self.historial.append(self.ruta_actual) # Nos guardamos la ruta actual en el historial
        self.adelante.clear() # Se limpia el historial del botón adelante

        if self.model.isDir(index): # Compruebo si es una carpeta o un archivo (True = Carpeta, False = Archivo)
            vista.setRootIndex(index) # Cambio la ruta (entro en la carpeta)
            self.ruta_actual = self.model.filePath(index) # Actualizo ruta actual
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.model.filePath(index))) # Abro el archivo

    def renombrar(self, index):
        nombre = self.model.fileName(index)
        carpeta = os.path.dirname(self.model.filePath(index))

        nuevo_nombre, ok = QInputDialog.getText(self, "Renombrar", "Nuevo Nombre:", text=nombre)
        if ok and nuevo_nombre:
            os.rename(self.model.filePath(index), os.path.join(carpeta, nuevo_nombre))

    def eliminar(self, index):
        send2trash(os.path.normpath(self.model.filePath(index))) # Lo manda a la papelera en lugar de outright eliminarlo

    def copiar(self, index):
        self.ruta_copiada = self.model.filePath(index)

    def pegar(self):
        if hasattr(self, "ruta_copiada"): # Si existe self.ruta_copiada
            nombre = os.path.basename(self.ruta_copiada)
            destino = os.path.normpath(os.path.join(self.ruta_actual, nombre))
            origen = os.path.normpath(self.ruta_copiada)

            if os.path.isdir(self.ruta_copiada): # Si es una carpeta
                shutil.copytree(self.ruta_copiada, destino) # Copia la carpeta con copytree
            else: # Si no
                try: # Intenta hacer subprocess.run
                    subprocess.run(["cmd", "/c", "copy", origen, destino], check=True)
                except PermissionError: # Si falla, devuelve mensaje de error
                    QMessageBox.warning(self, "Error", "El archivo está siendo usado por otro proceso")

    # Toolbar
    def toolbar(self):
        toolbar = QToolBar()
        self.addToolBar(toolbar)
        atras = QAction(QIcon(self.ruta_imagenes("atras.png")), "Atras", self)
        atras.triggered.connect(self.toolbar_boton_atras)
        toolbar.addAction(atras)

        toolbar.addSeparator()

        adelante = QAction(QIcon(self.ruta_imagenes("adelante.png")), "Adelante", self)
        adelante.triggered.connect(self.toolbar_boton_adelante)
        toolbar.addAction(adelante)

    # Botón atrás
    def toolbar_boton_atras(self):
        if self.historial: # Si existe algo en el historial
            self.adelante.append(self.ruta_actual) # Añade la ruta actual en el adelante
            self.ruta_actual = self.historial.pop() # Quita la ruta actual del historial
            index = self.model.index(self.ruta_actual) # Pilla la ruta recién quitada
            self.vista_activa.setRootIndex(index) # Cambia la ruta
    
    # Botón adelante
    def toolbar_boton_adelante(self):
        if self.adelante: # Si existe algo en adelante
            self.historial.append(self.ruta_actual) # Añade al historial la ruta actual
            self.ruta_actual = self.adelante.pop() # Quita la ruta actual del adelante
            index = self.model.index(self.ruta_actual) # Pilla la ruta recién quitada
            self.vista_activa.setRootIndex(index) # Cambia la ruta

    # Click Izquierdo
    def actualizar_seleccion(self):
        indexes = self.vista_activa.selectionModel().selectedIndexes() # Obtiene todos los objetos seleccionados en la vista actual
        if indexes: # Si existe alguno
            self.index_contextual = indexes[0] # Se toma el primero

def main():
    app = QApplication()
    explorador = Explorer()
    explorador.showMaximized()
    app.exec()

if __name__ == '__main__':
    main()