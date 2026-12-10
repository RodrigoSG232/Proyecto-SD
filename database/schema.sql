--
-- PostgreSQL database dump
--

\restrict 3VkfcilGzMb0acSjfyAcS3vdbp43Z35nTTON3k0humWTwVhVhMqgKd3N3Fblci5

-- Dumped from database version 18.4
-- Dumped by pg_dump version 18.4

-- Started on 2026-12-09 17:40:07

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- TOC entry 222 (class 1259 OID 16935)
-- Name: historial_precios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.historial_precios (
    id_historial bigint NOT NULL,
    id_producto bigint NOT NULL,
    precio_anterior numeric(12,2) NOT NULL,
    precio_nuevo numeric(12,2) NOT NULL,
    version bigint NOT NULL,
    motivo text,
    fecha_cambio timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT historial_precios_precio_anterior_check CHECK ((precio_anterior >= (0)::numeric)),
    CONSTRAINT historial_precios_precio_nuevo_check CHECK ((precio_nuevo >= (0)::numeric)),
    CONSTRAINT historial_precios_version_check CHECK ((version >= 1))
);


--
-- TOC entry 221 (class 1259 OID 16934)
-- Name: historial_precios_id_historial_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.historial_precios ALTER COLUMN id_historial ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.historial_precios_id_historial_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 226 (class 1259 OID 16995)
-- Name: intentos_sync; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.intentos_sync (
    id_intento bigint NOT NULL,
    id_operacion bigint NOT NULL,
    numero_intento integer NOT NULL,
    resultado character varying(30) NOT NULL,
    codigo_respuesta character varying(30),
    mensaje_error text,
    duracion_ms integer,
    respuesta_shopify jsonb,
    fecha_intento timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT intentos_sync_duracion_ms_check CHECK ((duracion_ms >= 0)),
    CONSTRAINT intentos_sync_numero_intento_check CHECK ((numero_intento >= 1))
);


--
-- TOC entry 225 (class 1259 OID 16994)
-- Name: intentos_sync_id_intento_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.intentos_sync ALTER COLUMN id_intento ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.intentos_sync_id_intento_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 224 (class 1259 OID 16960)
-- Name: operaciones_sync; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.operaciones_sync (
    id_operacion bigint NOT NULL,
    id_producto bigint NOT NULL,
    clave_idempotencia character varying(100) NOT NULL,
    precio_objetivo numeric(12,2) NOT NULL,
    version bigint NOT NULL,
    estado character varying(25) DEFAULT 'PENDIENTE'::character varying NOT NULL,
    cantidad_intentos integer DEFAULT 0 NOT NULL,
    ultimo_error text,
    proximo_reintento timestamp with time zone DEFAULT now(),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    fecha_sincronizacion timestamp with time zone,
    CONSTRAINT operaciones_sync_cantidad_intentos_check CHECK ((cantidad_intentos >= 0)),
    CONSTRAINT operaciones_sync_estado_check CHECK (((estado)::text = ANY ((ARRAY['PENDIENTE'::character varying, 'ENVIANDO'::character varying, 'SINCRONIZADO'::character varying, 'REINTENTO'::character varying, 'INCIERTO'::character varying, 'ERROR'::character varying, 'OBSOLETO'::character varying])::text[]))),
    CONSTRAINT operaciones_sync_precio_objetivo_check CHECK ((precio_objetivo >= (0)::numeric)),
    CONSTRAINT operaciones_sync_version_check CHECK ((version >= 1))
);


--
-- TOC entry 223 (class 1259 OID 16959)
-- Name: operaciones_sync_id_operacion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.operaciones_sync ALTER COLUMN id_operacion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.operaciones_sync_id_operacion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 220 (class 1259 OID 16903)
-- Name: productos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.productos (
    id_producto bigint NOT NULL,
    nombre character varying(150) NOT NULL,
    descripcion text,
    categoria character varying(100),
    shopify_product_id character varying(100) NOT NULL,
    shopify_variant_id character varying(100) NOT NULL,
    precio_actual numeric(12,2) NOT NULL,
    precio_sincronizado numeric(12,2),
    moneda character(3) DEFAULT 'PEN'::bpchar NOT NULL,
    version_precio bigint DEFAULT 1 NOT NULL,
    version_sincronizada bigint DEFAULT 0 NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT productos_check CHECK ((version_sincronizada <= version_precio)),
    CONSTRAINT productos_precio_actual_check CHECK ((precio_actual >= (0)::numeric)),
    CONSTRAINT productos_precio_sincronizado_check CHECK ((precio_sincronizado >= (0)::numeric)),
    CONSTRAINT productos_version_precio_check CHECK ((version_precio >= 1)),
    CONSTRAINT productos_version_sincronizada_check CHECK ((version_sincronizada >= 0))
);


--
-- TOC entry 219 (class 1259 OID 16902)
-- Name: productos_id_producto_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.productos ALTER COLUMN id_producto ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.productos_id_producto_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 4903 (class 2606 OID 16953)
-- Name: historial_precios historial_precios_id_producto_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.historial_precios
    ADD CONSTRAINT historial_precios_id_producto_version_key UNIQUE (id_producto, version);


--
-- TOC entry 4905 (class 2606 OID 16951)
-- Name: historial_precios historial_precios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.historial_precios
    ADD CONSTRAINT historial_precios_pkey PRIMARY KEY (id_historial);


--
-- TOC entry 4915 (class 2606 OID 17011)
-- Name: intentos_sync intentos_sync_id_operacion_numero_intento_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intentos_sync
    ADD CONSTRAINT intentos_sync_id_operacion_numero_intento_key UNIQUE (id_operacion, numero_intento);


--
-- TOC entry 4917 (class 2606 OID 17009)
-- Name: intentos_sync intentos_sync_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intentos_sync
    ADD CONSTRAINT intentos_sync_pkey PRIMARY KEY (id_intento);


--
-- TOC entry 4909 (class 2606 OID 16986)
-- Name: operaciones_sync operaciones_sync_clave_idempotencia_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operaciones_sync
    ADD CONSTRAINT operaciones_sync_clave_idempotencia_key UNIQUE (clave_idempotencia);


--
-- TOC entry 4911 (class 2606 OID 16988)
-- Name: operaciones_sync operaciones_sync_id_producto_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operaciones_sync
    ADD CONSTRAINT operaciones_sync_id_producto_version_key UNIQUE (id_producto, version);


--
-- TOC entry 4913 (class 2606 OID 16984)
-- Name: operaciones_sync operaciones_sync_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operaciones_sync
    ADD CONSTRAINT operaciones_sync_pkey PRIMARY KEY (id_operacion);


--
-- TOC entry 4899 (class 2606 OID 16931)
-- Name: productos productos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_pkey PRIMARY KEY (id_producto);


--
-- TOC entry 4901 (class 2606 OID 16933)
-- Name: productos productos_shopify_variant_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_shopify_variant_id_key UNIQUE (shopify_variant_id);


--
-- TOC entry 4906 (class 1259 OID 17018)
-- Name: idx_historial_producto_fecha; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_historial_producto_fecha ON public.historial_precios USING btree (id_producto, fecha_cambio DESC);


--
-- TOC entry 4907 (class 1259 OID 17017)
-- Name: idx_sync_pendientes; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sync_pendientes ON public.operaciones_sync USING btree (estado, proximo_reintento);


--
-- TOC entry 4918 (class 2606 OID 16954)
-- Name: historial_precios historial_precios_id_producto_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.historial_precios
    ADD CONSTRAINT historial_precios_id_producto_fkey FOREIGN KEY (id_producto) REFERENCES public.productos(id_producto);


--
-- TOC entry 4920 (class 2606 OID 17012)
-- Name: intentos_sync intentos_sync_id_operacion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intentos_sync
    ADD CONSTRAINT intentos_sync_id_operacion_fkey FOREIGN KEY (id_operacion) REFERENCES public.operaciones_sync(id_operacion);


--
-- TOC entry 4919 (class 2606 OID 16989)
-- Name: operaciones_sync operaciones_sync_id_producto_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operaciones_sync
    ADD CONSTRAINT operaciones_sync_id_producto_fkey FOREIGN KEY (id_producto) REFERENCES public.productos(id_producto);


-- Completed on 2026-12-09 17:40:07

--
-- PostgreSQL database dump complete
--

\unrestrict 3VkfcilGzMb0acSjfyAcS3vdbp43Z35nTTON3k0humWTwVhVhMqgKd3N3Fblci5
