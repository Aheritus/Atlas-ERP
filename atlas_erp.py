"""
================================================================================
ATLAS ERP - SISTEMA DE GESTÃO EMPRESARIAL COMPLETO
================================================================================
Versão: 2.0.0 - Código Unificado e Funcional

FUNCIONALIDADES:
✅ Autenticação JWT (Login/Register)
✅ CRUD de Usuários
✅ CRUD de Clientes
✅ CRUD de Produtos com Estoque
✅ Vendas com controle de estoque
✅ Dashboard com métricas
✅ Documentação Swagger automática
✅ Banco SQLite (pronto para PostgreSQL)
✅ CORS configurado
✅ Tratamento de erros

COMO EXECUTAR:
1. pip install fastapi uvicorn sqlalchemy python-jose[cryptography] passlib[bcrypt] python-multipart pydantic pydantic-settings python-dotenv
2. python atlas_erp.py
3. Acesse: http://localhost:8000
4. Documentação: http://localhost:8000/docs
5. Credenciais: admin / admin123
================================================================================
"""

# ============================================================================
# IMPORTAÇÕES
# ============================================================================

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse

from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, Enum as SQLEnum, Text, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship
from sqlalchemy.sql import func

from pydantic import BaseModel, EmailStr, Field, ConfigDict
from pydantic_settings import BaseSettings

from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from enum import Enum as PyEnum
from jose import JWTError, jwt
from passlib.context import CryptContext
import uvicorn
import os

# ============================================================================
# CONFIGURAÇÃO (Pydantic Settings V2)
# ============================================================================

class Settings(BaseSettings):
    """Configurações da aplicação"""

    # Aplicação
    APP_NAME: str = "Atlas ERP"
    APP_VERSION: str = "2.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"

    # Segurança
    SECRET_KEY: str = "atlas-erp-secret-key-change-in-production-2024"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Banco de Dados
    DATABASE_URL: str = "sqlite:///./atlas_erp.db"

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000"
    ]

    model_config = ConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()

# ============================================================================
# BANCO DE DADOS
# ============================================================================

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    """Dependência para obter sessão do banco"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ============================================================================
# DOMÍNIO - ENUMS
# ============================================================================

class UserRole(str, PyEnum):
    """Papéis de usuário"""
    ADMIN = "admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"
    VIEWER = "viewer"

class MovementType(str, PyEnum):
    """Tipos de movimento de estoque"""
    IN = "in"
    OUT = "out"

# ============================================================================
# MODELOS SQLALCHEMY
# ============================================================================

class User(Base):
    """Modelo de Usuário"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    role = Column(SQLEnum(UserRole), default=UserRole.EMPLOYEE)
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class Client(Base):
    """Modelo de Cliente"""
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    document = Column(String(20), unique=True, index=True, nullable=False)
    email = Column(String(100), nullable=False)
    phone = Column(String(20))
    address = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class Product(Base):
    """Modelo de Produto"""
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    sku = Column(String(50), unique=True, index=True, nullable=False)
    price = Column(Float, nullable=False)
    cost = Column(Float)
    category = Column(String(50))
    stock_quantity = Column(Integer, default=0)
    min_stock = Column(Integer, default=5)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class Sale(Base):
    """Modelo de Venda"""
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    total_amount = Column(Float, nullable=False)
    payment_method = Column(String(50))
    status = Column(String(20), default="paid")
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relacionamentos
    client = relationship("Client")

class SaleItem(Base):
    """Modelo de Item de Venda"""
    __tablename__ = "sale_items"

    id = Column(Integer, primary_key=True, index=True)
    sale_id = Column(Integer, ForeignKey("sales.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    total_price = Column(Float, nullable=False)

    # Relacionamentos
    sale = relationship("Sale")
    product = relationship("Product")

class StockMovement(Base):
    """Modelo de Movimento de Estoque"""
    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    type = Column(SQLEnum(MovementType), nullable=False)
    description = Column(String(255))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relacionamentos
    product = relationship("Product")

# ============================================================================
# SCHEMAS PYDANTIC
# ============================================================================

# ----- Usuários -----
class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    full_name: str = Field(..., min_length=3, max_length=100)
    role: UserRole = UserRole.EMPLOYEE

class UserCreate(UserBase):
    password: str = Field(..., min_length=6)

class UserUpdate(BaseModel):
    username: Optional[str] = Field(None, min_length=3, max_length=50)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=3, max_length=100)
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None

class UserResponse(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class LoginRequest(BaseModel):
    username: str
    password: str

# ----- Clientes -----
class ClientBase(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    document: str = Field(..., min_length=11, max_length=18)
    email: EmailStr
    phone: Optional[str] = Field(None, max_length=20)
    address: Optional[str] = None

class ClientCreate(ClientBase):
    pass

class ClientUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=100)
    document: Optional[str] = Field(None, min_length=11, max_length=18)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=20)
    address: Optional[str] = None
    is_active: Optional[bool] = None

class ClientResponse(ClientBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

# ----- Produtos -----
class ProductBase(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    description: Optional[str] = None
    sku: str = Field(..., min_length=3, max_length=50)
    price: float = Field(..., gt=0)
    cost: Optional[float] = Field(None, gt=0)
    category: Optional[str] = Field(None, max_length=50)
    min_stock: Optional[int] = Field(5, ge=0)

class ProductCreate(ProductBase):
    stock_quantity: Optional[int] = Field(0, ge=0)

class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=100)
    description: Optional[str] = None
    sku: Optional[str] = Field(None, min_length=3, max_length=50)
    price: Optional[float] = Field(None, gt=0)
    cost: Optional[float] = Field(None, gt=0)
    category: Optional[str] = Field(None, max_length=50)
    min_stock: Optional[int] = Field(None, ge=0)
    stock_quantity: Optional[int] = Field(None, ge=0)
    is_active: Optional[bool] = None

class ProductResponse(ProductBase):
    id: int
    stock_quantity: int
    min_stock: int
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

# ----- Vendas -----
class SaleItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)

class SaleCreate(BaseModel):
    client_id: int
    items: List[SaleItemCreate]
    payment_method: Optional[str] = None
    notes: Optional[str] = None

class SaleItemResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    quantity: int
    unit_price: float
    total_price: float

    model_config = ConfigDict(from_attributes=True)

class SaleResponse(BaseModel):
    id: int
    client_id: int
    client_name: str
    total_amount: float
    payment_method: Optional[str]
    status: str
    notes: Optional[str]
    created_at: datetime
    items: List[SaleItemResponse]

    model_config = ConfigDict(from_attributes=True)

# ============================================================================
# SEGURANÇA
# ============================================================================

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_PREFIX}/auth/login")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica se a senha está correta"""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """Gera hash da senha"""
    return pwd_context.hash(password)

def create_access_token(data: dict) -> str:
    """Cria token JWT"""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:
    """Obtém o usuário atual a partir do token"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais inválidas",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.username == username, User.is_active == True).first()
    if user is None:
        raise credentials_exception
    return user

async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """Verifica se o usuário está ativo"""
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Usuário inativo")
    return current_user

def require_admin(current_user: User = Depends(get_current_active_user)) -> User:
    """Verifica se o usuário é administrador"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado. Necessário privilégios de administrador"
        )
    return current_user

# ============================================================================
# FUNÇÕES AUXILIARES
# ============================================================================

def update_stock(db: Session, product_id: int, quantity: int, movement_type: MovementType, description: str = None):
    """Atualiza o estoque de um produto"""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produto não encontrado")

    if movement_type == MovementType.IN:
        product.stock_quantity += quantity
    else:
        if product.stock_quantity < quantity:
            raise HTTPException(status_code=400, detail="Estoque insuficiente")
        product.stock_quantity -= quantity

    movement = StockMovement(
        product_id=product_id,
        quantity=quantity,
        type=movement_type,
        description=description or f"Movimento {movement_type.value}"
    )
    db.add(movement)
    db.commit()
    db.refresh(product)

# ============================================================================
# APLICAÇÃO FASTAPI
# ============================================================================

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
    ## Atlas ERP - Sistema de Gestão Empresarial
    
    ### Funcionalidades
    - **Autenticação**: Login/Register com JWT
    - **Clientes**: CRUD completo
    - **Produtos**: CRUD com controle de estoque
    - **Vendas**: Registro com atualização automática de estoque
    - **Dashboard**: Métricas e indicadores
    
    ### Credenciais Padrão
    - **Usuário**: admin
    - **Senha**: admin123
    
    ### Documentação
    - [Swagger UI](/docs) - Interface interativa
    - [ReDoc](/redoc) - Documentação completa
    """,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================================
# ROTAS DE AUTENTICAÇÃO
# ============================================================================

@app.post(f"{settings.API_PREFIX}/auth/register", response_model=UserResponse, status_code=201, tags=["Autenticação"])
async def register_user(user_data: UserCreate, db: Session = Depends(get_db)):
    """
    Registra um novo usuário

    - **username**: Nome de usuário único (3-50 caracteres)
    - **email**: Email válido
    - **password**: Senha com mínimo 6 caracteres
    - **full_name**: Nome completo
    - **role**: Papel do usuário (admin, manager, employee, viewer)
    """
    # Verificar se já existe
    existing = db.query(User).filter(
        (User.username == user_data.username) | (User.email == user_data.email)
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Usuário ou email já cadastrado")

    # Criar usuário
    user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=get_password_hash(user_data.password),
        full_name=user_data.full_name,
        role=user_data.role
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@app.post(f"{settings.API_PREFIX}/auth/login", response_model=TokenResponse, tags=["Autenticação"])
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """
    Faz login e retorna token JWT

    - **username**: Nome de usuário
    - **password**: Senha
    """
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário ou senha incorretos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Usuário inativo")

    # Atualizar último login
    user.last_login = datetime.utcnow()
    db.commit()

    access_token = create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer", "user": user}

@app.get(f"{settings.API_PREFIX}/auth/me", response_model=UserResponse, tags=["Autenticação"])
async def get_current_user_info(current_user: User = Depends(get_current_active_user)):
    """Retorna informações do usuário atual"""
    return current_user

# ============================================================================
# ROTAS DE CLIENTES
# ============================================================================

@app.get(f"{settings.API_PREFIX}/clients", response_model=List[ClientResponse], tags=["Clientes"])
async def list_clients(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Lista todos os clientes com paginação e busca"""
    query = db.query(Client).filter(Client.is_active == True)

    if search:
        search_term = f"%{search}%"
        query = query.filter(
            (Client.name.ilike(search_term)) |
            (Client.document.ilike(search_term)) |
            (Client.email.ilike(search_term))
        )

    return query.offset(skip).limit(limit).all()

# CORRIGIDO: Endpoint com {{client_id}} em vez de rota/variavel
@app.get(f"{settings.API_PREFIX}/clients/{{client_id}}", response_model=ClientResponse, tags=["Clientes"])
async def get_client(
    client_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Retorna um cliente específico pelo ID"""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    return client

@app.post(f"{settings.API_PREFIX}/clients", response_model=ClientResponse, status_code=201, tags=["Clientes"])
async def create_client(
    client_data: ClientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Cria um novo cliente"""
    # Verificar documento duplicado
    existing = db.query(Client).filter(Client.document == client_data.document).first()
    if existing:
        raise HTTPException(status_code=400, detail="Documento já cadastrado")

    # Verificar email duplicado
    existing = db.query(Client).filter(Client.email == client_data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email já cadastrado")

    client = Client(**client_data.model_dump())
    db.add(client)
    db.commit()
    db.refresh(client)
    return client

@app.put(f"{settings.API_PREFIX}/clients/{{client_id}}", response_model=ClientResponse, tags=["Clientes"])
async def update_client(
    client_id: int,
    client_data: ClientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Atualiza um cliente existente"""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    update_data = client_data.model_dump(exclude_unset=True)

    # Verificar duplicidade de documento
    if 'document' in update_data:
        existing = db.query(Client).filter(
            Client.document == update_data['document'],
            Client.id != client_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="Documento já cadastrado")

    for key, value in update_data.items():
        setattr(client, key, value)

    db.commit()
    db.refresh(client)
    return client

@app.delete(f"{settings.API_PREFIX}/clients/{{client_id}}", tags=["Clientes"])
async def delete_client(
    client_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Remove um cliente (soft delete) - Apenas administradores"""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    client.is_active = False
    db.commit()
    return {"message": "Cliente removido com sucesso"}

# ============================================================================
# ROTAS DE PRODUTOS
# ============================================================================

@app.get(f"{settings.API_PREFIX}/products", response_model=List[ProductResponse], tags=["Produtos"])
async def list_products(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Lista todos os produtos com filtros"""
    query = db.query(Product).filter(Product.is_active == True)

    if search:
        search_term = f"%{search}%"
        query = query.filter(
            (Product.name.ilike(search_term)) |
            (Product.sku.ilike(search_term)) |
            (Product.description.ilike(search_term))
        )

    if category:
        query = query.filter(Product.category == category)

    return query.offset(skip).limit(limit).all()

@app.get(f"{settings.API_PREFIX}/products/{{product_id}}", response_model=ProductResponse, tags=["Produtos"])
async def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Retorna um produto específico pelo ID"""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    return product

@app.post(f"{settings.API_PREFIX}/products", response_model=ProductResponse, status_code=201, tags=["Produtos"])
async def create_product(
    product_data: ProductCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Cria um novo produto"""
    # Verificar SKU duplicado
    existing = db.query(Product).filter(Product.sku == product_data.sku).first()
    if existing:
        raise HTTPException(status_code=400, detail="SKU já cadastrado")

    product = Product(**product_data.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product

@app.put(f"{settings.API_PREFIX}/products/{{product_id}}", response_model=ProductResponse, tags=["Produtos"])
async def update_product(
    product_id: int,
    product_data: ProductUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Atualiza um produto existente"""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produto não encontrado")

    update_data = product_data.model_dump(exclude_unset=True)

    # Verificar duplicidade de SKU
    if 'sku' in update_data:
        existing = db.query(Product).filter(
            Product.sku == update_data['sku'],
            Product.id != product_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="SKU já cadastrado")

    for key, value in update_data.items():
        setattr(product, key, value)

    db.commit()
    db.refresh(product)
    return product

@app.delete(f"{settings.API_PREFIX}/products/{{product_id}}", tags=["Produtos"])
async def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Remove um produto (soft delete) - Apenas administradores"""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produto não encontrado")

    product.is_active = False
    db.commit()
    return {"message": "Produto removido com sucesso"}

# ============================================================================
# ROTAS DE VENDAS
# ============================================================================

@app.get(f"{settings.API_PREFIX}/sales", tags=["Vendas"])
async def list_sales(
    skip: int = 0,
    limit: int = 100,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Lista todas as vendas"""
    query = db.query(Sale).join(Client)

    if status:
        query = query.filter(Sale.status == status)

    sales = query.order_by(Sale.created_at.desc()).offset(skip).limit(limit).all()

    result = []
    for sale in sales:
        items = db.query(SaleItem).filter(SaleItem.sale_id == sale.id).all()
        result.append({
            'id': sale.id,
            'client_id': sale.client_id,
            'client_name': sale.client.name,
            'total_amount': sale.total_amount,
            'payment_method': sale.payment_method,
            'status': sale.status,
            'notes': sale.notes,
            'created_at': sale.created_at,
            'items': [
                {
                    'id': item.id,
                    'product_id': item.product_id,
                    'product_name': item.product.name,
                    'quantity': item.quantity,
                    'unit_price': item.unit_price,
                    'total_price': item.total_price
                }
                for item in items
            ]
        })

    return result

@app.post(f"{settings.API_PREFIX}/sales", status_code=201, tags=["Vendas"])
async def create_sale(
    sale_data: SaleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Cria uma nova venda

    O estoque é atualizado automaticamente.
    """
    # Verificar cliente
    client = db.query(Client).filter(Client.id == sale_data.client_id, Client.is_active == True).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    total_amount = 0
    items_data = []

    # Processar cada item
    for item in sale_data.items:
        product = db.query(Product).filter(Product.id == item.product_id, Product.is_active == True).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Produto {item.product_id} não encontrado")

        if product.stock_quantity < item.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Estoque insuficiente para {product.name}. Disponível: {product.stock_quantity}"
            )

        total_price = product.price * item.quantity
        total_amount += total_price

        items_data.append({
            'product_id': product.id,
            'quantity': item.quantity,
            'unit_price': product.price,
            'total_price': total_price
        })

        # Atualizar estoque
        product.stock_quantity -= item.quantity

    # Criar venda
    sale = Sale(
        client_id=sale_data.client_id,
        total_amount=total_amount,
        payment_method=sale_data.payment_method,
        status='paid',
        notes=sale_data.notes
    )
    db.add(sale)
    db.flush()

    # Criar itens da venda
    for item_data in items_data:
        sale_item = SaleItem(
            sale_id=sale.id,
            product_id=item_data['product_id'],
            quantity=item_data['quantity'],
            unit_price=item_data['unit_price'],
            total_price=item_data['total_price']
        )
        db.add(sale_item)

    db.commit()
    db.refresh(sale)

    return {
        'success': True,
        'sale_id': sale.id,
        'total_amount': total_amount,
        'message': 'Venda criada com sucesso'
    }

# ============================================================================
# ROTAS DE ESTOQUE
# ============================================================================

@app.get(f"{settings.API_PREFIX}/stock/low", tags=["Estoque"])
async def get_low_stock(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Retorna produtos com estoque baixo"""
    products = db.query(Product).filter(
        Product.is_active == True,
        Product.stock_quantity <= Product.min_stock
    ).all()

    return {
        'count': len(products),
        'products': [
            {
                'id': p.id,
                'name': p.name,
                'sku': p.sku,
                'stock': p.stock_quantity,
                'min_stock': p.min_stock
            }
            for p in products
        ]
    }

@app.post(f"{settings.API_PREFIX}/stock/movement", tags=["Estoque"])
async def create_stock_movement(
    product_id: int,
    quantity: int,
    movement_type: MovementType,
    description: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Registra uma movimentação de estoque"""
    update_stock(db, product_id, quantity, movement_type, description)
    return {
        'message': 'Movimento registrado com sucesso',
        'product_id': product_id
    }

# ============================================================================
# ROTAS DO DASHBOARD
# ============================================================================

@app.get(f"{settings.API_PREFIX}/dashboard", tags=["Dashboard"])
async def get_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Retorna métricas para o dashboard"""
    # Totais
    total_clients = db.query(Client).filter(Client.is_active == True).count()
    total_products = db.query(Product).filter(Product.is_active == True).count()

    # Vendas do mês
    current_month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly_sales = db.query(Sale).filter(Sale.created_at >= current_month_start).all()
    monthly_total = len(monthly_sales)
    monthly_revenue = sum(s.total_amount for s in monthly_sales)

    # Produtos com estoque baixo
    low_stock = db.query(Product).filter(
        Product.is_active == True,
        Product.stock_quantity <= Product.min_stock
    ).all()

    # Últimas vendas
    recent_sales = db.query(Sale).order_by(Sale.created_at.desc()).limit(5).all()

    return {
        'total_clients': total_clients,
        'total_products': total_products,
        'monthly_sales': monthly_total,
        'monthly_revenue': float(monthly_revenue),
        'low_stock_products': [
            {'name': p.name, 'stock': p.stock_quantity, 'min_stock': p.min_stock}
            for p in low_stock
        ],
        'recent_sales': [
            {
                'id': s.id,
                'client': s.client.name,
                'total': s.total_amount,
                'date': s.created_at
            }
            for s in recent_sales
        ]
    }

# ============================================================================
# ROTA RAIZ E HEALTH CHECK
# ============================================================================

@app.get("/", tags=["Página Inicial"])
async def root():
    """Página inicial da API"""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "docs": "/docs",
        "redoc": "/redoc",
        "api_prefix": settings.API_PREFIX,
        "endpoints": {
            "auth": f"{settings.API_PREFIX}/auth/login, {settings.API_PREFIX}/auth/register",
            "clients": f"{settings.API_PREFIX}/clients (GET, POST)",
            "products": f"{settings.API_PREFIX}/products (GET, POST)",
            "sales": f"{settings.API_PREFIX}/sales (GET, POST)",
            "dashboard": f"{settings.API_PREFIX}/dashboard"
        }
    }

@app.get("/health", tags=["Health"])
async def health_check():
    """Verifica se a API está saudável"""
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "database": "connected",
        "timestamp": datetime.utcnow().isoformat()
    }

# ============================================================================
# INICIALIZAÇÃO DO BANCO DE DADOS
# ============================================================================

def init_database():
    """Cria as tabelas e um usuário admin padrão"""
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # Verificar se já existe admin
        admin = db.query(User).filter(User.username == "admin").first()
        if not admin:
            admin_user = User(
                username="admin",
                email="admin@atlas.com",
                hashed_password=get_password_hash("admin123"),
                full_name="Administrador do Sistema",
                role=UserRole.ADMIN
            )
            db.add(admin_user)
            db.commit()
            print("✅ Usuário admin criado: admin / admin123")

        # Verificar se há produtos de exemplo
        if db.query(Product).count() == 0:
            products = [
                Product(
                    name="Notebook Dell Inspiron",
                    description="Notebook 15.6\", i5, 8GB RAM, SSD 256GB",
                    sku="NB-001",
                    price=3500.00,
                    cost=2800.00,
                    category="Eletrônicos",
                    stock_quantity=10,
                    min_stock=3
                ),
                Product(
                    name="Smartphone Samsung Galaxy S21",
                    description="Smartphone 6.2\", 8GB RAM, 128GB",
                    sku="SM-001",
                    price=2500.00,
                    cost=2000.00,
                    category="Eletrônicos",
                    stock_quantity=15,
                    min_stock=5
                ),
                Product(
                    name="Mouse Logitech MX Master 3",
                    description="Mouse sem fio, ergonômico, recarregável",
                    sku="MS-001",
                    price=450.00,
                    cost=350.00,
                    category="Periféricos",
                    stock_quantity=25,
                    min_stock=5
                ),
                Product(
                    name="Monitor LG 27\" 4K",
                    description="Monitor 27\", 4K UHD, IPS, HDR",
                    sku="MN-001",
                    price=1800.00,
                    cost=1400.00,
                    category="Monitores",
                    stock_quantity=8,
                    min_stock=3
                ),
                Product(
                    name="Cadeira Gamer RGB",
                    description="Cadeira gamer com iluminação RGB, ajustável",
                    sku="CG-001",
                    price=1200.00,
                    cost=950.00,
                    category="Móveis",
                    stock_quantity=5,
                    min_stock=2
                )
            ]
            db.add_all(products)
            db.commit()
            print("✅ Produtos de exemplo criados")

        # Verificar se há clientes de exemplo
        if db.query(Client).count() == 0:
            clients = [
                Client(
                    name="João Silva",
                    document="123.456.789-00",
                    email="joao@email.com",
                    phone="(11) 99999-9999",
                    address="Rua A, 123 - São Paulo, SP"
                ),
                Client(
                    name="Maria Santos",
                    document="987.654.321-00",
                    email="maria@email.com",
                    phone="(11) 88888-8888",
                    address="Rua B, 456 - São Paulo, SP"
                ),
                Client(
                    name="Empresa XYZ Ltda",
                    document="12.345.678/0001-90",
                    email="contato@xyz.com",
                    phone="(11) 77777-7777",
                    address="Av. Central, 789 - São Paulo, SP"
                )
            ]
            db.add_all(clients)
            db.commit()
            print("✅ Clientes de exemplo criados")

    except Exception as e:
        print(f"⚠️ Erro ao inicializar banco: {e}")
        db.rollback()
    finally:
        db.close()

# ============================================================================
# EXECUÇÃO
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION}")
    print("=" * 70)

    print("\n📦 Inicializando banco de dados...")
    init_database()

    print("\n🌐 Iniciando servidor...")
    print(f"\n📌 Acesse: http://localhost:8000")
    print(f"📚 Documentação: http://localhost:8000/docs")
    print(f"📖 ReDoc: http://localhost:8000/redoc")
    print(f"\n🔑 Credenciais padrão:")
    print("   👤 Usuário: admin")
    print("   🔒 Senha: admin123")
    print("\n" + "=" * 70)
    print("✅ Servidor pronto para uso!")
    print("ℹ️  Pressione CTRL+C para parar")
    print("=" * 70 + "\n")

    uvicorn.run(
        "atlas_erp:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
""""" Por Heriton Jones"""""