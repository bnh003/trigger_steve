"""
BNH BANQUE - MODÈLE
Base de données SQLite avec transactions
Monnaie : Ariary (Ar)
UN SEUL TRIGGER
"""

import sqlite3
import os

class Modele:
    
    def __init__(self, db_name="bnh_banque.db"):
        self.db_name = db_name
        self.conn = None
        self.connecter()
        self.creer_tables()
        self.creer_trigger()
        print(f"✅ Base de données: {self.db_name}")
        self.afficher_statistiques()

    def connecter(self):
        self.conn = sqlite3.connect(self.db_name)
        self.conn.execute("PRAGMA foreign_keys = ON")

    def creer_tables(self):
        # Table des comptes
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS comptes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                numero_compte TEXT UNIQUE NOT NULL,
                nom_titulaire TEXT NOT NULL,
                solde REAL NOT NULL DEFAULT 0,
                date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Table des logs
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                details TEXT,
                date_heure TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Table des transactions
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                compte_source_id INTEGER,
                compte_dest_id INTEGER,
                montant REAL NOT NULL,
                date_heure TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (compte_source_id) REFERENCES comptes(id) ON DELETE CASCADE,
                FOREIGN KEY (compte_dest_id) REFERENCES comptes(id) ON DELETE CASCADE
            )
        """)
        
        self.conn.commit()
        print("✅ Tables créées")

    def creer_trigger(self):
        """UN SEUL TRIGGER : Vérification du solde (empêche les soldes négatifs)"""
        try:
            self.conn.execute("DROP TRIGGER IF EXISTS verifier_solde")
            self.conn.execute("""
                CREATE TRIGGER verifier_solde
                BEFORE UPDATE OF solde ON comptes
                FOR EACH ROW
                WHEN NEW.solde < 0
                BEGIN
                    SELECT RAISE(ABORT, 'Erreur: Le solde ne peut pas être négatif');
                END;
            """)
            
            self.conn.commit()
            print("✅ 1 trigger créé (verifier_solde)")
        except Exception as e:
            print(f"⚠️ Note: {e}")

    def ajouter_compte(self, numero, nom, solde_initial):
        try:
            with self.conn:
                self.conn.execute(
                    "INSERT INTO comptes (numero_compte, nom_titulaire, solde) VALUES (?, ?, ?)",
                    (numero, nom.upper(), solde_initial)
                )
                # Log manuel
                self.conn.execute(
                    "INSERT INTO logs (action, details) VALUES (?, ?)",
                    ("CREATION_COMPTE", f"Compte {numero} créé pour {nom} - Solde initial: {solde_initial} Ar")
                )
            return True, "Compte créé avec succès"
        except sqlite3.IntegrityError:
            return False, "Erreur: Ce numéro de compte existe déjà"
        except Exception as e:
            return False, f"Erreur: {str(e)}"

    def supprimer_compte(self, compte_id):
        try:
            compte = self.get_compte_par_id(compte_id)
            if not compte:
                return False, "Compte introuvable"
            
            with self.conn:
                # Log manuel pour la suppression
                self.conn.execute(
                    "INSERT INTO logs (action, details) VALUES (?, ?)",
                    ("SUPPRESSION_COMPTE", f"Compte {compte[1]} supprimé (solde: {compte[3]} Ar)")
                )
                # Supprimer les transactions
                self.conn.execute("DELETE FROM transactions WHERE compte_source_id = ?", (compte_id,))
                self.conn.execute("DELETE FROM transactions WHERE compte_dest_id = ?", (compte_id,))
                # Supprimer le compte
                self.conn.execute("DELETE FROM comptes WHERE id = ?", (compte_id,))
            
            return True, "Compte supprimé avec succès"
        except Exception as e:
            return False, f"Erreur: {str(e)}"

    def get_comptes(self):
        curseur = self.conn.execute(
            "SELECT id, numero_compte, nom_titulaire, solde FROM comptes ORDER BY id"
        )
        return curseur.fetchall()

    def get_compte_par_id(self, compte_id):
        curseur = self.conn.execute(
            "SELECT id, numero_compte, nom_titulaire, solde FROM comptes WHERE id = ?",
            (compte_id,)
        )
        return curseur.fetchone()
    
    def get_compte_par_nom(self, nom_titulaire):
        curseur = self.conn.execute(
            "SELECT id, numero_compte, nom_titulaire, solde FROM comptes WHERE UPPER(nom_titulaire) = UPPER(?)",
            (nom_titulaire.strip(),)
        )
        return curseur.fetchone()

    def effectuer_virement_par_nom(self, nom_source, nom_dest, montant):
        try:
            with self.conn:
                source = self.get_compte_par_nom(nom_source)
                dest = self.get_compte_par_nom(nom_dest)
                
                if not source:
                    return False, f"Compte source introuvable : '{nom_source}'"
                if not dest:
                    return False, f"Compte destination introuvable : '{nom_dest}'"
                
                id_source, numero_source, nom_source_complet, solde_source = source
                id_dest, numero_dest, nom_dest_complet, solde_dest = dest
                
                if id_source == id_dest:
                    return False, "Impossible de faire un virement vers le même compte"
                if solde_source < montant:
                    return False, f"Solde insuffisant sur {nom_source_complet} - Solde: {solde_source:,.0f} Ar"
                
                self.conn.execute("UPDATE comptes SET solde = solde - ? WHERE id = ?", (montant, id_source))
                self.conn.execute("UPDATE comptes SET solde = solde + ? WHERE id = ?", (montant, id_dest))
                self.conn.execute(
                    "INSERT INTO transactions (compte_source_id, compte_dest_id, montant) VALUES (?, ?, ?)",
                    (id_source, id_dest, montant)
                )
                
                # Log manuel pour le virement
                self.conn.execute(
                    "INSERT INTO logs (action, details) VALUES (?, ?)",
                    ("VIREMENT", f"Virement de {montant:,.0f} Ar de {nom_source_complet} vers {nom_dest_complet}")
                )
            
            return True, f"Virement de {montant:,.0f} Ar effectué de {nom_source_complet} vers {nom_dest_complet}"
        except Exception as e:
            return False, f"Erreur technique: {str(e)}"

    def get_logs(self):
        curseur = self.conn.execute(
            "SELECT id, action, details, date_heure FROM logs ORDER BY date_heure DESC LIMIT 50"
        )
        return curseur.fetchall()
    
    def get_transactions_recentes(self):
        curseur = self.conn.execute("""
            SELECT 
                t.id, 
                c1.nom_titulaire as source_nom,
                c2.nom_titulaire as dest_nom,
                t.montant, 
                t.date_heure 
            FROM transactions t
            LEFT JOIN comptes c1 ON t.compte_source_id = c1.id
            LEFT JOIN comptes c2 ON t.compte_dest_id = c2.id
            ORDER BY t.date_heure DESC 
            LIMIT 20
        """)
        return curseur.fetchall()
    
    def afficher_statistiques(self):
        try:
            curseur = self.conn.execute("SELECT COUNT(*) FROM comptes")
            nb_comptes = curseur.fetchone()[0]
            curseur = self.conn.execute("SELECT COUNT(*) FROM transactions")
            nb_transactions = curseur.fetchone()[0]
            curseur = self.conn.execute("SELECT COUNT(*) FROM logs")
            nb_logs = curseur.fetchone()[0]
            print(f"📊 Statistiques: {nb_comptes} compte(s), {nb_transactions} transaction(s), {nb_logs} log(s)")
        except:
            pass
    
    def fermer_connexion(self):
        if self.conn:
            self.conn.close()
            print("🔒 Connexion fermée")# Trigger unique
